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

import logging
import re
from dataclasses import dataclass
from uuid import UUID

import httpx
from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import bindparam, delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.knowledge_base import KnowledgeBase
from app.services.embeddings import embed_passages, embed_query

logger = logging.getLogger(__name__)

# Sentence enders, Arabic included: ۔ (Urdu/Arabic full stop) and ؟ (question
# mark) matter here — splitting only on "." would treat an entire Arabic
# paragraph as one sentence.
_SENTENCE_END = re.compile(r"(?<=[.!?؟۔])\s+")
_PARAGRAPH_BREAK = re.compile(r"\n\s*\n")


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

    The title is part of each chunk's embedded text, so replacing a document
    re-embeds it under the same title and stays comparable with the rest.

    Args:
        session: Open database session.
        tenant_id: Owning tenant.
        title: Document title; also the identity used for replacement.
        content: The document text.
        client: Injected HTTP client for the embedding call (used by tests).

    Returns:
        The number of chunks stored. Zero if the document was blank.

    Raises:
        EmbeddingError: If the embeddings provider could not be used.
    """
    chunks = chunk_text(content)
    if not chunks:
        logger.warning("rag.ingest_empty tenant=%s title=%s", tenant_id, title)
        return 0

    # The title goes into the vector, not just beside it. It is a human-written
    # summary of what the chunk covers, and it carries the words a customer
    # actually types: the delivery chunk's body never says "الشحن", so "الشحن
    # بكام؟" scored it 0.103 — below any usable floor — until the title was
    # embedded with it. Stored content stays the chunk alone, and the title is
    # part of the prompt section anyway, so what the model reads is unchanged.
    vectors = await embed_passages(
        [f"{title}: {chunk}" for chunk in chunks], client=client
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
                embedding=vector,
            )
            for index, (chunk, vector) in enumerate(zip(chunks, vectors))
        ]
    )
    await session.commit()
    logger.info(
        "rag.ingested tenant=%s title=%s chunks=%d characters=%d",
        tenant_id,
        title,
        len(chunks),
        len(content),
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
    """
    if not chunks:
        return ""
    lines = [
        "\n\n### معلومات موثوقة عن النشاط التجاري",
        "استخدم هذه المعلومات للإجابة على سؤال العميل. لا تخترع أي تفاصيل "
        "غير مذكورة هنا (الأسعار، المدة، الشروط). لو السؤال مش موجود في "
        "المعلومات دي، قول إنك هتحوّله لموظف خدمة العملاء.",
        "",
    ]
    for chunk in chunks:
        lines.append(f"- ({chunk.title}) {chunk.content}")
    return "\n".join(lines)
