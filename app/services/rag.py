"""Retrieval-augmented generation over a tenant's knowledge base.

The bot's failure mode without this is not hallucination — it is helplessness.
Asked "how much is delivery to Alexandria?", a model with no business context
answers honestly that it does not know and hands off to a human, which is
correct behaviour and a useless product. The knowledge lives here.

Two design choices carry most of the weight:

* A row is a **chunk**, not a document. Embedding a whole policy page returns
  the page and buries the sentence that answered the question.
* Retrieval has a **score floor**. Below it, nothing is injected at all. Five
  loosely-related chunks are worse than none: they give the model plausible
  material to invent from, which is how a bot ends up confidently quoting a
  delivery price that does not exist.
"""

import asyncio
import logging
import re
from dataclasses import dataclass
from pathlib import Path
from uuid import UUID

import httpx
from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import bindparam, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.knowledge_base import KnowledgeBase
from app.services.embeddings import embed_passages, embed_query
from app.services.llm import LLMError, chat_completion

logger = logging.getLogger(__name__)

# Sentence enders, Arabic included: ۔ (Urdu/Arabic full stop) and ؟ (question
# mark) matter here — splitting only on "." would treat an entire Arabic
# paragraph as one sentence.
_SENTENCE_END = re.compile(r"(?<=[.!?؟۔])\s+")
_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")

# Numbering and bullets a model adds despite being asked not to, Arabic-Indic
# digits (٠-٩) included — models switch to them unpredictably in Arabic output.
_LIST_PREFIX = re.compile(r"^\s*(?:[-*•·–—]|\d+\s*[.)\-:]|[٠-٩]+\s*[.)\-:])\s*")

# A generated "question" longer than this is a paragraph: the model ignored the
# one-per-line instruction. Dropping it is better than embedding prose.
_QUESTION_MAX_CHARS = 120

_QUESTION_PROMPT = """\
إنت بتجهّز قاعدة معرفة لنشاط تجاري في مصر.

اكتب {count} أسئلة قصيرة بالعامية المصرية — زي اللي العميل بيكتبه فعلاً على \
الواتساب — والإجابة على كل سؤال منهم موجودة في النص اللي تحت.

قواعد:
- سؤال واحد بس في كل سطر.
- من غير ترقيم، ومن غير شرح، ومن غير أي كلام تاني قبل أو بعد الأسئلة.
- خلي السؤال قصير قد ما تقدر: ٥ كلمات أو أقل.
- استخدم نفس الكلمات اللي العميل بيكتبها، مش نفس كلمات النص.

النص:
{chunk}"""


@dataclass
class RetrievedChunk:
    """One knowledge chunk that cleared the relevance floor."""

    title: str
    content: str
    chunk_index: int
    score: float


def _split_oversized(paragraph: str, size: int) -> list[str]:
    """Break a paragraph that is itself larger than a chunk.

    Tries sentence boundaries first, then falls back to word boundaries, so a
    chunk never ends mid-word and never exceeds ``size`` by more than one word.
    """
    if len(paragraph) <= size:
        return [paragraph]

    pieces: list[str] = []
    current = ""
    for sentence in _SENTENCE_END.split(paragraph):
        if len(sentence) > size:
            # A single enormous "sentence" (no punctuation, or a wall of text).
            if current:
                pieces.append(current)
                current = ""
            words: list[str] = []
            for word in sentence.split():
                if len(word) <= size:
                    words.append(word)
                else:
                    # A single token bigger than an entire chunk: a long URL, a
                    # pasted blob, a script that does not use spaces. There is no
                    # boundary to split on, so cut it at the budget — leaving it
                    # whole would breach the size contract this function exists
                    # to guarantee, and an oversized chunk is rejected outright
                    # by the embedding provider.
                    words.extend(word[at : at + size] for at in range(0, len(word), size))
            line = ""
            for word in words:
                if line and len(line) + len(word) + 1 > size:
                    pieces.append(line)
                    line = word
                else:
                    line = f"{line} {word}".strip()
            if line:
                current = line
            continue
        if current and len(current) + len(sentence) + 1 > size:
            pieces.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        pieces.append(current)
    return pieces


def chunk_text(
    text: str, *, size: int | None = None, overlap: int | None = None
) -> list[str]:
    """Split a document into overlapping chunks for embedding.

    Paragraph boundaries are respected where they fall inside the budget, and
    consecutive chunks share a tail so a fact split across a boundary is still
    present in full in at least one chunk.

    Args:
        text: The document text.
        size: Target chunk size in characters; defaults to the configured value.
        overlap: Characters shared with the previous chunk.

    Returns:
        The chunks, in document order. Empty if the document is blank.
    """
    size = size or settings.rag_chunk_chars
    overlap = settings.rag_chunk_overlap if overlap is None else overlap
    if not text or not text.strip():
        return []

    paragraphs: list[str] = []
    for block in _PARAGRAPH_BREAK.split(text.strip()):
        block = block.strip()
        if block:
            paragraphs.extend(_split_oversized(block, size))

    chunks: list[str] = []
    current = ""
    for paragraph in paragraphs:
        if not current:
            current = paragraph
        elif len(current) + len(paragraph) + 2 <= size:
            current = f"{current}\n\n{paragraph}"
        else:
            chunks.append(current)
            carry = ""
            if overlap > 0:
                # Cut the tail at a word boundary; a mid-word overlap start
                # embeds a fragment that matches nothing. A carry that does not
                # fit alongside the next paragraph is dropped rather than
                # trimmed: the size limit is a hard contract (an oversized chunk
                # is rejected by the embedding provider), while the overlap is
                # only a nicety.
                tail = current[-overlap:]
                space = tail.find(" ")
                candidate = tail[space + 1 :] if space != -1 else ""
                if len(candidate) + len(paragraph) + 2 <= size:
                    carry = candidate
            current = f"{carry}\n\n{paragraph}".strip() if carry else paragraph
    if current:
        chunks.append(current)
    return chunks


# The tenant-supplied knowledge files an import reads. Deliberately narrow:
# anything else in the folder is a note to a human, not knowledge to embed.
DOCUMENT_SUFFIXES = (".md", ".txt")

# ``KnowledgeBase.title`` is String(255); a heading longer than this would be
# rejected by the database on insert.
_TITLE_MAX_CHARS = 255

# A leading markdown H1, which is how a knowledge file names its topic.
_H1 = re.compile(r"^\s*#\s+(?P<title>[^#\n].*?)\s*$")


def document_title(path: Path, text: str) -> str:
    """Decide what a knowledge file is called.

    The title is not a label — ``ingest_document`` embeds it into every chunk's
    vector, and it is what makes a customer's wording reach the right passage.
    The knowledge chunk for delivery never contains the word "الشحن", so
    "الشحن بكام؟" scored it 0.103 — below any usable floor — until the title
    carried the word. An Arabic heading written by the business reproduces that,
    where the filename ``delivery.md`` would embed an English word no customer
    types.

    The trade-off is that the title is also how ``ingest_document`` identifies
    what to replace, so renaming a heading orphans the previous chunks instead of
    replacing them. ``scripts/ingest.py --prune`` reports and removes them.

    Args:
        path: The file the text came from, used for the fallback title.
        text: The file's contents.

    Returns:
        The first H1 heading if the file opens with one, otherwise the filename
        stem. Truncated to fit the column either way.
    """
    for line in text.splitlines():
        if not line.strip():
            continue
        match = _H1.match(line)
        # Only the first non-blank line can name the document, so this decides.
        # A heading of nothing but punctuation ("# ---") is a divider rather
        # than a name: it would embed as noise and make a useless replacement
        # key, so it falls back to the filename like any other unhelpful opener.
        if match and any(char.isalnum() for char in match.group("title")):
            return match.group("title").strip()[:_TITLE_MAX_CHARS]
        break
    return path.stem[:_TITLE_MAX_CHARS]


def discover_documents(paths: list[Path]) -> list[Path]:
    """Expand the given files and directories into the documents to import.

    Ordered so that two runs over the same folder ingest in the same sequence,
    which keeps the printed report and the log comparable.

    Args:
        paths: Files or directories. A directory is searched one level deep and
            filtered to ``.md``/``.txt``; a file named explicitly is taken as
            given, whatever its extension. Missing paths are skipped silently —
            the caller reports the ones it was given.

    Returns:
        The files to import, sorted by path.
    """
    found: list[Path] = []
    for path in paths:
        if path.is_dir():
            found.extend(
                child
                for child in path.iterdir()
                if child.is_file() and child.suffix.lower() in DOCUMENT_SUFFIXES
            )
        elif path.is_file():
            found.append(path)
    return sorted(set(found), key=lambda p: str(p))


def _parse_questions(text: str, count: int) -> list[str]:
    """Pull questions out of a model's reply.

    Line-based rather than JSON: models keep their output on separate lines far
    more reliably than they keep a JSON schema, especially in Arabic, and a
    parse failure here would silently cost the document its vocabulary bridge.

    Args:
        text: The model's raw reply.
        count: Maximum questions to keep.

    Returns:
        The questions, deduplicated, in the order the model wrote them.
    """
    questions: list[str] = []
    for line in text.splitlines():
        candidate = _LIST_PREFIX.sub("", line).strip()
        if not candidate or len(candidate) > _QUESTION_MAX_CHARS:
            continue
        if candidate not in questions:
            questions.append(candidate)
        if len(questions) >= count:
            break
    return questions


async def generate_questions(
    chunk: str,
    *,
    title: str,
    count: int | None = None,
    client: httpx.AsyncClient | None = None,
) -> list[str]:
    """Ask a model which customer questions this chunk answers.

    This exists because of the measured failure, not a theory about it: a
    business writes "التوصيل والشحن" and a customer types "الشحن بكام؟", and
    without a bridge between those vocabularies the chunk is unreachable at any
    usable relevance floor. Generating the questions costs one call per chunk —
    affordable because ingestion is off the request path.

    These are sampled at the configured temperature and then embedded alongside
    the chunk, which makes a document's vector irreproducible across ingests:
    the same query scored 0.154 against a chunk on one ingest and 0.160 on the
    next, with no change to the content. Ordering survives it — the right
    document still comes first — but a relevance floor cannot be tuned to
    within that band, and re-ingesting can drop a question below the floor.

    Args:
        chunk: The chunk text.
        title: Its document title, for context.
        count: How many questions to ask for; defaults to the configured value.
        client: Injected HTTP client, forwarded to the model call.

    Returns:
        The questions, or an empty list if the model chain failed — a document
        with a weak vector is still worth storing, so this never raises.
    """
    if not settings.rag_generate_questions:
        return []

    wanted = count or settings.rag_questions_per_chunk
    prompt = _QUESTION_PROMPT.format(count=wanted, chunk=f"{title}: {chunk}")
    try:
        result = await chat_completion(
            [{"role": "user", "content": prompt}],
            max_tokens=settings.rag_question_max_tokens,
            client=client,
        )
    except LLMError as exc:
        logger.warning(
            "rag.questions_failed title=%s error=%s — ingesting without them", title, exc
        )
        return []

    questions = _parse_questions(result.text, wanted)
    if not questions:
        logger.warning(
            "rag.questions_unusable title=%s reply_chars=%d — the model did not "
            "answer one per line",
            title,
            len(result.text),
        )
    return questions


def embedding_text(title: str, chunk: str, questions: list[str]) -> str:
    """Compose the text a chunk is embedded as.

    The title and the generated questions are both in here and neither is in the
    stored content: they are retrieval keys, not knowledge. What the model reads
    when the chunk is retrieved is the content alone.
    """
    parts = [f"{title}: {chunk}"]
    if questions:
        parts.append("\n".join(questions))
    return "\n".join(parts)


async def _questions_for(
    chunks: list[str], title: str, *, client: httpx.AsyncClient | None
) -> list[list[str]]:
    """Generate questions for every chunk, with bounded concurrency.

    Sequential calls would make importing a twenty-chunk document a ten-minute
    operation; unbounded ones would fire twenty requests at a provider that
    rate-limits. The semaphore is the compromise.

    Args:
        chunks: The document's chunks.
        title: Document title.
        client: Injected HTTP client.

    Returns:
        One list of questions per chunk, in order.
    """
    if not settings.rag_generate_questions:
        return [[] for _ in chunks]

    limit = asyncio.Semaphore(settings.rag_question_concurrency)

    async def one(chunk: str) -> list[str]:
        async with limit:
            return await generate_questions(chunk, title=title, client=client)

    return list(await asyncio.gather(*(one(chunk) for chunk in chunks)))


async def ingest_document(
    session: AsyncSession,
    tenant_id: UUID,
    title: str,
    content: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> int:
    """Chunk, embed, and store a document, replacing any earlier version of it.

    Re-ingesting the same title replaces its chunks rather than appending, so
    running an import twice is idempotent instead of doubling the knowledge base
    with near-duplicate rows that compete for the same retrieval slots.

    The title and any generated questions are part of each chunk's embedded
    text, so replacing a document re-embeds it under the same title and stays
    comparable with the rest.

    Args:
        session: Open database session.
        tenant_id: Owning tenant.
        title: Document title; also the identity used for replacement.
        content: The document text.
        client: Injected HTTP client for the embedding and model calls (used by
            tests).

    Returns:
        The number of chunks stored. Zero if the document was blank.

    Raises:
        EmbeddingError: If the embeddings provider could not be used.
    """
    chunks = chunk_text(content)
    if not chunks:
        logger.warning("rag.ingest_empty tenant=%s title=%s", tenant_id, title)
        return 0

    questions = await _questions_for(chunks, title, client=client)

    # The title goes into the vector, not just beside it. It is a human-written
    # summary of what the chunk covers, and it carries the words a customer
    # actually types: the delivery chunk's body never says "الشحن", so "الشحن
    # بكام؟" scored it 0.103 — below any usable floor — until the title was
    # embedded with it. Stored content stays the chunk alone, and the title is
    # part of the prompt section anyway, so what the model reads is unchanged.
    vectors = await embed_passages(
        [
            embedding_text(title, chunk, chunk_questions)
            for chunk, chunk_questions in zip(chunks, questions)
        ],
        client=client,
    )

    await session.execute(
        delete(KnowledgeBase).where(
            KnowledgeBase.tenant_id == tenant_id, KnowledgeBase.title == title
        )
    )
    session.add_all(
        [
            KnowledgeBase(
                tenant_id=tenant_id,
                title=title,
                content=chunk,
                chunk_index=index,
                questions=chunk_questions,
                embedding=vector,
            )
            for index, (chunk, chunk_questions, vector) in enumerate(
                zip(chunks, questions, vectors)
            )
        ]
    )
    await session.commit()
    logger.info(
        "rag.ingested tenant=%s title=%s chunks=%d characters=%d questions=%d",
        tenant_id,
        title,
        len(chunks),
        len(content),
        sum(len(chunk_questions) for chunk_questions in questions),
    )
    return len(chunks)


async def search(
    session: AsyncSession,
    tenant_id: UUID,
    query: str,
    *,
    limit: int | None = None,
    min_score: float | None = None,
    client: httpx.AsyncClient | None = None,
) -> list[RetrievedChunk]:
    """Find the knowledge chunks most relevant to a query.

    Args:
        session: Open database session.
        tenant_id: Tenant whose knowledge to search.
        query: The user's message.
        limit: Maximum chunks to return; defaults to the configured value.
        min_score: Cosine similarity floor; defaults to the configured value.
        client: Injected HTTP client for the embedding call (used by tests).

    Returns:
        Matching chunks, most similar first. Empty when retrieval is disabled,
        when the query is blank, or when nothing clears the floor.
    """
    if not settings.rag_enabled or not query.strip():
        return []

    limit = limit or settings.rag_top_k
    floor = settings.rag_min_score if min_score is None else min_score
    vector = await embed_query(query, client=client)

    # The type must be stated explicitly: the column is halfvec, and a bare
    # Python list binds as an untyped parameter that asyncpg cannot adapt.
    query_vector = bindparam(
        "query_vector", vector, type_=HALFVEC(settings.embedding_dimension)
    )
    distance = KnowledgeBase.embedding.cosine_distance(query_vector)
    statement = (
        select(KnowledgeBase, distance.label("distance"))
        .where(
            KnowledgeBase.tenant_id == tenant_id,
            KnowledgeBase.embedding.is_not(None),
        )
        .order_by(distance)
        .limit(limit)
    )
    rows = (await session.execute(statement)).all()

    results: list[RetrievedChunk] = []
    for document, raw_distance in rows:
        score = 1.0 - float(raw_distance)
        if score < floor:
            continue
        results.append(
            RetrievedChunk(
                title=document.title,
                content=document.content,
                chunk_index=document.chunk_index,
                score=score,
            )
        )

    logger.info(
        "rag.search tenant=%s query_chars=%d considered=%d kept=%d floor=%.2f",
        tenant_id,
        len(query),
        len(rows),
        len(results),
        floor,
    )
    return results


def build_knowledge_block(chunks: list[RetrievedChunk]) -> str:
    """Render retrieved chunks as a prompt section.

    Args:
        chunks: Chunks to include.

    Returns:
        The section, or an empty string when there is nothing to add — an empty
        heading would only invite the model to fill the silence.

    The closing instruction is not decoration. Measured live: handed the opening
    hours for "عايز أفتح حساب بنكي" (bank account), the model deflected correctly
    *and then* appended "خدمة العملاء متاحة من السبت للخميس من 10 الصبح لحد 10
    بالليل" — a true fact, from a document the question was not about, offered as
    a closing pleasantry. The score floor cannot prevent this: the question that
    leaked and the question the feature exists to rescue ("التوصيل بكام؟") score
    0.154 and 0.154. Retrieval decides what the model *may* see; only this
    instruction decides whether it says it.
    """
    if not chunks:
        return ""
    lines = [
        "\n\n### معلومات موثوقة عن النشاط التجاري",
        "استخدم هذه المعلومات للإجابة على سؤال العميل. لا تخترع أي تفاصيل "
        "غير مذكورة هنا (الأسعار، المدة، الشروط).",
        "مهم: المعلومات دي للإجابة على سؤال العميل بس. لو السؤال مش عنها، "
        "متذكرش أي حاجة منها خالص — ولا حتى في آخر الرد كزيادة أو كلام "
        "ترحيبي — وقول بس إنك هتحوّل العميل لموظف خدمة العملاء.",
        "",
    ]
    for chunk in chunks:
        lines.append(f"- ({chunk.title}) {chunk.content}")
    return "\n".join(lines)
