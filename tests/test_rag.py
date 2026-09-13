"""Retrieval-augmented generation tests.

Three layers, each covering a different way RAG fails quietly:

* **Chunking and prompt rendering** — pure functions. A chunk that breaches the
  size budget is rejected by the embedding provider; a chunk that loses text is
  knowledge the bot will never have.
* **The embeddings client** — a mock transport. The dangerous bug here is
  transposing vectors or sending passages as queries: cosine similarity still
  returns numbers, so nothing raises and retrieval just gets worse.
* **Retrieval and its wiring into the reply** — the real Postgres, with vectors
  chosen so similarity is arithmetic rather than a judgement call.
"""

import json
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import delete, select, text

from app.core.config import settings
from app.core.database import async_session_factory
from app.models.knowledge_base import KnowledgeBase
from app.models.message import Message
from app.models.tenant import Tenant
from app.services.embeddings import EmbeddingError, embed_texts
from app.services.llm import CompletionResult, LLMError
from app.services.rag import (
    embedding_text,
    _parse_questions,
    build_knowledge_block,
    chunk_text,
    discover_documents,
    document_title,
    generate_questions,
    ingest_document,
    search,
)
from app.services.replies import build_reply, persist_assistant_message
from tests.conftest import fake_vector, seed_conversation

DELIVERY_DOC = (
    "التوصيل متاح لجميع محافظات مصر. تكلفة التوصيل داخل القاهرة والجيزة 35 جنيه، "
    "وخارج القاهرة 60 جنيه. التوصيل خلال 3 أيام عمل."
)
HOURS_DOC = "مواعيد العمل من السبت للخميس، من 10 صباحاً حتى 10 مساءً."


def cosine_vector(similarity: float) -> list[float]:
    """A unit vector at a known cosine distance from ``fake_vector(axis=0)``.

    Args:
        similarity: The cosine similarity to the axis-0 unit vector, in [-1, 1].

    Returns:
        A unit vector in the axis-0/axis-1 plane at that similarity.
    """
    values = [0.0] * settings.embedding_dimension
    values[0] = similarity
    values[1] = (1.0 - similarity**2) ** 0.5
    return values


async def store_chunk(
    tenant_id: UUID,
    title: str,
    content: str,
    vector: list[float],
    *,
    chunk_index: int = 0,
) -> None:
    """Write one knowledge row with an explicit embedding."""
    async with async_session_factory() as session:
        session.add(
            KnowledgeBase(
                tenant_id=tenant_id,
                title=title,
                content=content,
                chunk_index=chunk_index,
                embedding=vector,
            )
        )
        await session.commit()


async def ingest(tenant_id: UUID, title: str, content: str) -> int:
    """Ingest through a session of its own, the way a caller actually does."""
    async with async_session_factory() as session:
        return await ingest_document(session, tenant_id, title, content)


@pytest.fixture
def query_on_axis_zero(monkeypatch: pytest.MonkeyPatch) -> None:
    """Point queries down the axis the stored test vectors are measured from.

    Overrides the autouse stub so similarity to a stored chunk is exactly the
    value ``cosine_vector`` was built with.
    """

    async def _fixed(text: str, **kwargs: Any) -> list[float]:
        return fake_vector(axis=0)

    monkeypatch.setattr("app.services.rag.embed_query", _fixed)


class TestChunkText:
    """Splitting documents, where silent text loss hides."""

    def test_blank_document_produces_nothing(self) -> None:
        """Whitespace is not knowledge."""
        assert chunk_text("") == []
        assert chunk_text("   \n\n  ") == []

    def test_short_document_stays_whole(self) -> None:
        """A document inside the budget is not split at all."""
        assert chunk_text(DELIVERY_DOC) == [DELIVERY_DOC]

    def test_every_chunk_respects_the_budget(self) -> None:
        """No chunk may exceed the configured size.

        This is the contract the embedding provider enforces by rejecting the
        request, and it is easy to breach: an overlap carried onto a nearly-full
        next paragraph used to push a chunk past the limit.
        """
        size = 200
        documents = [
            "\n\n".join(f"الفقرة رقم {n} " + "كلمة " * 40 for n in range(12)),
            "ب" * 5000,
            " ".join(["طويل"] * 900),
            "A" * 150 + "\n\n" + "B" * 150,
            "جملة واحدة بلا أي ترقيم " * 100,
        ]
        for document in documents:
            chunks = chunk_text(document, size=size, overlap=50)
            assert chunks, "a non-empty document must produce chunks"
            assert max(len(chunk) for chunk in chunks) <= size

    def test_a_single_oversized_token_is_split(self) -> None:
        """A token longer than a whole chunk has no boundary to split on.

        A long URL, a pasted blob, or a script that does not use spaces: leaving
        it whole breaches the size contract, so it is cut at the budget.
        """
        chunks = chunk_text("م" * 2500, size=900, overlap=0)

        assert len(chunks) == 3
        assert all(len(chunk) <= 900 for chunk in chunks)
        assert "".join(chunks) == "م" * 2500, "no characters may be lost"

    def test_paragraphs_are_kept_together_while_they_fit(self) -> None:
        """A short second paragraph joins the first rather than starting a chunk."""
        chunks = chunk_text("الفقرة الأولى.\n\nالفقرة الثانية.", size=900)

        assert len(chunks) == 1
        assert "الفقرة الأولى." in chunks[0]
        assert "الفقرة الثانية." in chunks[0]

    def test_adjacent_chunks_overlap(self) -> None:
        """A fact straddling a boundary appears whole in one of the chunks."""
        document = "\n\n".join(f"فقرة رقم {n} فيها كلام كثير " * 6 for n in range(6))
        chunks = chunk_text(document, size=300, overlap=60)

        assert len(chunks) > 1
        for previous, following in zip(chunks, chunks[1:]):
            first_words = following.split()[:2]
            assert any(word in previous for word in first_words), (
                "each chunk should carry a tail of the one before it"
            )

    def test_arabic_question_mark_ends_a_sentence(self) -> None:
        """Splitting only on '.' would treat a whole Arabic paragraph as one unit."""
        document = "عندكم توصيل؟ نعم التوصيل متاح. " * 20
        chunks = chunk_text(document, size=200, overlap=0)

        assert len(chunks) > 1
        assert all(len(chunk) <= 200 for chunk in chunks)
        assert "عندكم توصيل؟" in " ".join(chunks), "no text may be dropped"

    def test_content_is_never_lost(self) -> None:
        """Every word of the source appears in at least one chunk."""
        document = "\n\n".join(
            f"الفقرة {n}: " + "نص تجريبي طويل " * 12 for n in range(8)
        )
        chunks = chunk_text(document, size=400, overlap=80)

        for word in ("الفقرة", "نص", "تجريبي"):
            assert word in " ".join(chunks)


class TestDocumentTitle:
    """What a knowledge file is called, which decides what it can be found by.

    The title is embedded into every chunk, so it is not cosmetic: the delivery
    chunk's body never says "الشحن", and "الشحن بكام؟" only reached it once the
    title carried the word. Getting this wrong makes a document unreachable.
    """

    def test_an_arabic_heading_becomes_the_title(self) -> None:
        """The customer's own vocabulary, written by the business."""
        text = "# التوصيل والشحن\n\nالتوصيل متاح لجميع محافظات مصر."
        assert document_title(Path("delivery.md"), text) == "التوصيل والشحن"

    def test_the_heading_may_be_indented_and_trailing_spaced(self) -> None:
        """Markdown tolerates both, so the parser has to as well."""
        assert document_title(Path("x.md"), "   #   مواعيد العمل   \n…") == "مواعيد العمل"

    def test_leading_blank_lines_do_not_hide_the_heading(self) -> None:
        """A file that opens with a newline still has a title."""
        assert document_title(Path("x.md"), "\n\n# الاسترجاع\n…") == "الاسترجاع"

    def test_a_file_without_a_heading_falls_back_to_its_name(self) -> None:
        """Better a plain title than none: the stem still identifies the file."""
        assert document_title(Path("returns.md"), "لا يوجد عنوان") == "returns"

    def test_a_heading_of_punctuation_is_not_a_title(self) -> None:
        """'# ---' is a divider, not a name, and would embed as noise."""
        assert document_title(Path("notes.md"), "# ---\nمحتوى") == "notes"

    def test_a_second_level_heading_is_not_the_title(self) -> None:
        """Only the H1 names the document; a lone '##' would be a section."""
        assert document_title(Path("hours.md"), "## تفاصيل\nمحتوى") == "hours"

    def test_a_body_line_is_never_mistaken_for_a_heading(self) -> None:
        """The first line decides; text further down is body, not a title."""
        assert document_title(Path("prices.md"), "الأسعار كالتالي\n# ملاحظة") == "prices"

    def test_an_over_long_heading_is_truncated_to_fit_the_column(self) -> None:
        """KnowledgeBase.title is String(255); a longer one fails on insert."""
        title = document_title(Path("x.md"), f"# {'ع' * 400}")
        assert len(title) == 255

    def test_a_blank_file_still_yields_a_title(self) -> None:
        """Never empty: an empty title would be unusable as a replacement key."""
        assert document_title(Path("empty.md"), "") == "empty"
        assert document_title(Path("empty.md"), "   \n\n") == "empty"


class TestDiscoverDocuments:
    """Which files an import picks up, and in what order."""

    def test_a_directory_yields_its_markdown_and_text_files(self, tmp_path: Path) -> None:
        """The two formats a business would actually write in."""
        (tmp_path / "delivery.md").write_text("أ", encoding="utf-8")
        (tmp_path / "hours.txt").write_text("ب", encoding="utf-8")

        found = discover_documents([tmp_path])

        assert [p.name for p in found] == ["delivery.md", "hours.txt"]

    def test_other_extensions_are_ignored(self, tmp_path: Path) -> None:
        """A stray .pdf or .docx would be read as binary and embedded as noise."""
        (tmp_path / "delivery.md").write_text("أ", encoding="utf-8")
        (tmp_path / "menu.pdf").write_text("x", encoding="utf-8")
        (tmp_path / "notes.bak").write_text("x", encoding="utf-8")

        assert [p.name for p in discover_documents([tmp_path])] == ["delivery.md"]

    def test_the_order_is_stable_across_runs(self, tmp_path: Path) -> None:
        """Two imports of one folder must report and store in the same sequence."""
        for name in ("c.md", "a.md", "b.md"):
            (tmp_path / name).write_text("أ", encoding="utf-8")

        assert [p.name for p in discover_documents([tmp_path])] == [
            "a.md",
            "b.md",
            "c.md",
        ]

    def test_an_explicit_file_is_taken_whatever_its_extension(self, tmp_path: Path) -> None:
        """Naming a file is an instruction; only directories are filtered."""
        odd = tmp_path / "policies.markdown"
        odd.write_text("أ", encoding="utf-8")

        assert discover_documents([odd]) == [odd]

    def test_directories_are_not_searched_recursively(self, tmp_path: Path) -> None:
        """One level only, so a nested archive folder cannot be imported by accident."""
        (tmp_path / "delivery.md").write_text("أ", encoding="utf-8")
        nested = tmp_path / "archive"
        nested.mkdir()
        (nested / "old.md").write_text("ب", encoding="utf-8")

        assert [p.name for p in discover_documents([tmp_path])] == ["delivery.md"]

    def test_a_missing_path_is_skipped_rather_than_raising(self, tmp_path: Path) -> None:
        """A typo in one argument must not abandon the documents that do exist."""
        real = tmp_path / "delivery.md"
        real.write_text("أ", encoding="utf-8")

        assert discover_documents([tmp_path / "nope", real]) == [real]

    def test_the_same_file_twice_is_returned_once(self, tmp_path: Path) -> None:
        """A repeated argument must not import — and re-embed — the same file twice."""
        real = tmp_path / "delivery.md"
        real.write_text("أ", encoding="utf-8")

        assert discover_documents([real, real]) == [real]

    def test_nothing_found_is_an_empty_list(self, tmp_path: Path) -> None:
        """The caller reports this; it is not an error to raise here."""
        assert discover_documents([tmp_path]) == []


class TestBuildKnowledgeBlock:
    """Rendering retrieved chunks into the system prompt."""

    def test_no_chunks_adds_nothing(self) -> None:
        """An empty heading would only invite the model to fill the silence."""
        assert build_knowledge_block([]) == ""

    def test_chunks_are_labelled_with_their_source(self) -> None:
        """The model sees the text; the source title is there for traceability."""
        from app.services.rag import RetrievedChunk

        block = build_knowledge_block(
            [
                RetrievedChunk(
                    title="التوصيل", content=DELIVERY_DOC, chunk_index=0, score=0.8
                )
            ]
        )

        assert "التوصيل" in block
        assert "35 جنيه" in block
        assert "لا تخترع" in block, "the block must forbid inventing details"


class TestEmbedTexts:
    """The embeddings client, against a mock transport."""

    @pytest.fixture
    async def embedding_transport(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> AsyncIterator[tuple[httpx.AsyncClient, list[dict[str, Any]]]]:
        """A recording transport for ``/embeddings``, plus the requests it saw."""
        requests: list[dict[str, Any]] = []

        def handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            requests.append(body)
            return httpx.Response(
                200,
                json={
                    "data": [
                        {"index": index, "embedding": fake_vector(axis=index % 3)}
                        for index, _ in enumerate(body["input"])
                    ]
                },
            )

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        monkeypatch.setattr(settings, "nvidia_api_key", "test-key")
        yield client, requests
        await client.aclose()

    async def test_texts_are_batched(self, embedding_transport) -> None:
        """A large ingest is split into requests, not sent as one."""
        client, requests = embedding_transport

        vectors = await embed_texts(
            [f"نص {n}" for n in range(5)], client=client, batch_size=2
        )

        assert [len(body["input"]) for body in requests] == [2, 2, 1]
        assert len(vectors) == 5

    async def test_vectors_follow_the_provider_index_not_list_order(
        self, embedding_transport
    ) -> None:
        """The provider states which input each vector belongs to.

        Trusting list position would mis-pair vectors with chunks — a silent
        corruption that retrieval would never report.
        """
        client, _ = embedding_transport

        def reversed_handler(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            data = [
                {"index": index, "embedding": fake_vector(axis=index)}
                for index, _ in enumerate(body["input"])
            ]
            return httpx.Response(200, json={"data": list(reversed(data))})

        shuffled = httpx.AsyncClient(transport=httpx.MockTransport(reversed_handler))
        try:
            vectors = await embed_texts(["أ", "ب", "ج"], client=shuffled, batch_size=3)
        finally:
            await shuffled.aclose()

        assert vectors == [fake_vector(axis=0), fake_vector(axis=1), fake_vector(axis=2)]

    async def test_input_type_is_sent(self, embedding_transport) -> None:
        """Queries and passages live in different regions of the same space."""
        client, requests = embedding_transport

        await embed_texts(["سؤال"], input_type="query", client=client)

        assert requests[0]["input_type"] == "query"
        assert requests[0]["model"] == settings.embedding_model

    async def test_blank_text_is_rejected_before_the_call(self, embedding_transport) -> None:
        """Providers reject empty input; the failure should name the caller's bug."""
        client, requests = embedding_transport

        with pytest.raises(EmbeddingError):
            await embed_texts(["نص", "   "], client=client)

        assert requests == [], "nothing should be sent"

    async def test_http_error_names_the_provider_and_model(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A 404 on a catalogue model is the failure mode that hides for months."""
        monkeypatch.setattr(settings, "nvidia_api_key", "test-key")

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(404, text="Function not found for account")

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            with pytest.raises(EmbeddingError) as caught:
                await embed_texts(["نص"], client=client)
        finally:
            await client.aclose()

        message = str(caught.value)
        assert "404" in message
        assert settings.embedding_model in message

    async def test_transport_error_becomes_an_embedding_error(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Callers catch one exception type, not httpx internals."""
        monkeypatch.setattr(settings, "nvidia_api_key", "test-key")

        def handler(request: httpx.Request) -> httpx.Response:
            raise httpx.ConnectError("no route to host")

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            with pytest.raises(EmbeddingError):
                await embed_texts(["نص"], client=client)
        finally:
            await client.aclose()

    async def test_unconfigured_provider_is_named(self, monkeypatch: pytest.MonkeyPatch) -> None:
        """A missing key is a configuration mistake, not a downstream 401."""
        monkeypatch.setattr(settings, "nvidia_api_key", "")

        with pytest.raises(EmbeddingError, match="not configured"):
            await embed_texts(["نص"])

    async def test_malformed_response_is_rejected(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """No vectors, or a vector count that does not match the inputs."""
        monkeypatch.setattr(settings, "nvidia_api_key", "test-key")

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(200, json={"data": []})

        client = httpx.AsyncClient(transport=httpx.MockTransport(handler))
        try:
            with pytest.raises(EmbeddingError, match="no embeddings"):
                await embed_texts(["نص"], client=client)
        finally:
            await client.aclose()


class TestParseQuestions:
    """Reading a model's reply, which never follows the format exactly."""

    def test_plain_lines_are_kept_in_order(self) -> None:
        """The happy path: one question per line, as asked."""
        reply = "الشحن بكام؟\nبتوصلوا لأسوان؟\nالاسترجاع بياخد كام يوم؟"

        assert _parse_questions(reply, 4) == [
            "الشحن بكام؟",
            "بتوصلوا لأسوان؟",
            "الاسترجاع بياخد كام يوم؟",
        ]

    def test_numbering_and_bullets_are_stripped(self) -> None:
        """Models number their output whatever the prompt says."""
        reply = "1. الشحن بكام؟\n- بتوصلوا لأسوان؟\n* الاسترجاع بياخد كام يوم؟\n• التوصيل بكام؟"

        assert _parse_questions(reply, 4) == [
            "الشحن بكام؟",
            "بتوصلوا لأسوان؟",
            "الاسترجاع بياخد كام يوم؟",
            "التوصيل بكام؟",
        ]

    def test_arabic_indic_numbering_is_stripped(self) -> None:
        """Arabic output switches to ٠-٩ digits unpredictably."""
        assert _parse_questions("١. الشحن بكام؟\n٢) التوصيل بكام؟", 4) == [
            "الشحن بكام؟",
            "التوصيل بكام؟",
        ]

    def test_a_paragraph_is_not_a_question(self) -> None:
        """A model that ignores 'one per line' produces prose, not questions.

        Embedding a wall of Arabic as if it were a customer question would blur
        the chunk's vector instead of sharpening it, so over-long lines are
        dropped rather than stored.
        """
        reply = "الشحن بكام؟\n" + "ده شرح طويل جداً " * 20 + "\nالتوصيل بكام؟"

        assert _parse_questions(reply, 4) == ["الشحن بكام؟", "التوصيل بكام؟"]

    def test_duplicates_collapse(self) -> None:
        """A repeated question would double its weight in the vector."""
        assert _parse_questions("الشحن بكام؟\nالشحن بكام؟\nالتوصيل بكام؟", 4) == [
            "الشحن بكام؟",
            "التوصيل بكام؟",
        ]

    def test_the_count_is_respected(self) -> None:
        """The prompt asks for N; keep N."""
        reply = "\n".join(f"سؤال رقم {n}؟" for n in range(10))

        assert len(_parse_questions(reply, 3)) == 3

    def test_blank_lines_and_preamble_are_dropped(self) -> None:
        """A polite Arabic preamble is not a question."""
        assert _parse_questions("\n\nالشحن بكام؟\n\n", 4) == ["الشحن بكام؟"]


class RecordingQuestionModel:
    """A stand-in for the model that writes the ingest questions."""

    default_reply = "الشحن بكام؟\nالتوصيل بكام؟"

    def __init__(self, monkeypatch: pytest.MonkeyPatch) -> None:
        self.calls: list[dict[str, Any]] = []
        self._monkeypatch = monkeypatch

    def install(self, text: str | None = None) -> None:
        """Answer with ``text`` (or the default) and record every prompt."""
        reply = self.default_reply if text is None else text

        async def _reply(
            messages: list[dict[str, str]], **kwargs: Any
        ) -> CompletionResult:
            self.calls.append({"messages": messages, **kwargs})
            return CompletionResult(text=reply, model="test/model", completion_tokens=12)

        self._monkeypatch.setattr("app.services.rag.chat_completion", _reply)


@pytest.fixture
def question_model(monkeypatch: pytest.MonkeyPatch) -> RecordingQuestionModel:
    """Install a recording model in place of the question generator's call."""
    return RecordingQuestionModel(monkeypatch)


class TestGenerateQuestions:
    """Asking a model what customers would type."""

    async def test_the_chunk_and_the_count_reach_the_prompt(
        self, question_model: RecordingQuestionModel
    ) -> None:
        """The model has to see the text it is writing questions about."""
        question_model.install()

        questions = await generate_questions(DELIVERY_DOC, title="التوصيل والشحن")

        prompt = question_model.calls[0]["messages"][0]["content"]
        assert DELIVERY_DOC in prompt
        assert "التوصيل والشحن" in prompt
        assert str(settings.rag_questions_per_chunk) in prompt
        assert questions == ["الشحن بكام؟", "التوصيل بكام؟"]

    async def test_a_dead_model_chain_does_not_lose_the_document(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Questions sharpen retrieval; they are not worth failing an import over."""

        async def _boom(
            messages: list[dict[str, str]], **kwargs: Any
        ) -> CompletionResult:
            raise LLMError("all models failed", [])

        monkeypatch.setattr("app.services.rag.chat_completion", _boom)

        assert await generate_questions(DELIVERY_DOC, title="التوصيل") == []

    async def test_a_reply_with_no_usable_line_yields_nothing(
        self, question_model: RecordingQuestionModel
    ) -> None:
        """A model that answers with prose is not a reason to store prose."""
        question_model.install(text="طبعاً! دي أسئلة ممكن العميل يسألها: " + "كلام " * 40)

        assert await generate_questions(DELIVERY_DOC, title="التوصيل") == []

    async def test_the_kill_switch_skips_the_model(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Disabled means no call at all, not a call whose result is discarded."""
        monkeypatch.setattr(settings, "rag_generate_questions", False)

        async def _explode(
            messages: list[dict[str, str]], **kwargs: Any
        ) -> CompletionResult:
            raise AssertionError("question generation is disabled")

        monkeypatch.setattr("app.services.rag.chat_completion", _explode)

        assert await generate_questions(DELIVERY_DOC, title="التوصيل") == []


class TestEmbeddingText:
    """What actually goes into the vector."""

    def test_title_and_questions_are_embedded_with_the_chunk(self) -> None:
        """Both are retrieval keys: the title is the business's words, the
        questions are the customer's."""
        text = embedding_text("التوصيل والشحن", DELIVERY_DOC, ["الشحن بكام؟"])

        assert DELIVERY_DOC in text
        assert "التوصيل والشحن" in text
        assert "الشحن بكام؟" in text

    def test_no_questions_leaves_no_dangling_separator(self) -> None:
        """A chunk whose questions failed to generate embeds as it did before."""
        assert embedding_text("مواعيد العمل", HOURS_DOC, []) == (
            f"مواعيد العمل: {HOURS_DOC}"
        )


class TestIngestDocument:
    """Storing tenant knowledge."""

    async def test_document_becomes_indexed_chunks(self, tenant_id: UUID) -> None:
        """Chunks are stored in order, so neighbours can be recognised later."""
        long_document = "\n\n".join(f"فقرة رقم {n} " + "كلام " * 60 for n in range(5))

        async with async_session_factory() as session:
            count = await ingest_document(session, tenant_id, "التوصيل", long_document)
        assert count > 1
        async with async_session_factory() as session:
            rows = (
                (
                    await session.execute(
                        select(KnowledgeBase)
                        .where(KnowledgeBase.tenant_id == tenant_id)
                        .order_by(KnowledgeBase.chunk_index)
                    )
                )
                .scalars()
                .all()
            )
        assert [row.chunk_index for row in rows] == list(range(count))
        assert all(row.title == "التوصيل" for row in rows)
        assert all(row.embedding is not None for row in rows)

    async def test_reingesting_replaces_rather_than_appends(self, tenant_id: UUID) -> None:
        """Running an import twice must not double the knowledge base.

        Near-duplicate rows compete for the same retrieval slots, so the second
        copy of a document actively degrades the answer.
        """
        await ingest(tenant_id, "التوصيل", DELIVERY_DOC)
        await ingest(tenant_id, "التوصيل", DELIVERY_DOC)
        async with async_session_factory() as session:
            rows = (
                (
                    await session.execute(
                        select(KnowledgeBase).where(KnowledgeBase.tenant_id == tenant_id)
                    )
                )
                .scalars()
                .all()
            )
        assert len(rows) == 1

    async def test_updated_content_replaces_the_old_version(self, tenant_id: UUID) -> None:
        """A corrected price is what the bot quotes afterwards."""
        await ingest(tenant_id, "التوصيل", DELIVERY_DOC)
        await ingest(tenant_id, "التوصيل", "التوصيل داخل القاهرة 50 جنيه.")

        async with async_session_factory() as session:
            contents = (
                (
                    await session.execute(
                        select(KnowledgeBase.content).where(
                            KnowledgeBase.tenant_id == tenant_id
                        )
                    )
                )
                .scalars()
                .all()
            )
        assert contents == ["التوصيل داخل القاهرة 50 جنيه."]

    async def test_blank_document_stores_nothing(self, tenant_id: UUID) -> None:
        """An empty import is a no-op, not an empty chunk."""
        assert await ingest(tenant_id, "فاضي", "   \n  ") == 0

    async def test_generated_questions_are_stored_with_their_chunk(
        self, tenant_id: UUID
    ) -> None:
        """The questions are kept so re-embedding need not pay to make them again."""
        await ingest(tenant_id, "التوصيل والشحن", DELIVERY_DOC)

        async with async_session_factory() as session:
            row = (
                await session.execute(
                    select(KnowledgeBase).where(KnowledgeBase.tenant_id == tenant_id)
                )
            ).scalar_one()

        assert row.questions == ["سؤال عن التوصيل والشحن", "استفسار بخصوص التوصيل والشحن"]
        assert row.content == DELIVERY_DOC, "the questions are not part of the content"

    async def test_each_chunk_is_asked_about_separately(
        self, tenant_id: UUID, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A question about one chunk must not be attached to another."""
        asked: list[str] = []

        async def _per_chunk(chunk: str, *, title: str, **kwargs: Any) -> list[str]:
            asked.append(chunk)
            return [f"سؤال {len(asked)}؟"]

        monkeypatch.setattr("app.services.rag.generate_questions", _per_chunk)
        long_document = "\n\n".join(f"فقرة رقم {n} " + "كلام " * 60 for n in range(5))

        await ingest(tenant_id, "التوصيل", long_document)

        async with async_session_factory() as session:
            rows = (
                (
                    await session.execute(
                        select(KnowledgeBase)
                        .where(KnowledgeBase.tenant_id == tenant_id)
                        .order_by(KnowledgeBase.chunk_index)
                    )
                )
                .scalars()
                .all()
            )

        assert len(asked) == len(rows) > 1
        assert [row.questions for row in rows] == [
            [f"سؤال {n + 1}؟"] for n in range(len(rows))
        ]
        assert [row.content for row in rows] == asked

    async def test_a_questions_outage_still_ingests_the_document(
        self, tenant_id: UUID, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Losing the vocabulary bridge degrades retrieval; losing the document
        would mean the bot never heard of the business at all."""
        async def _down(chunk: str, *, title: str, **kwargs: Any) -> list[str]:
            return []

        monkeypatch.setattr("app.services.rag.generate_questions", _down)

        assert await ingest(tenant_id, "التوصيل", DELIVERY_DOC) == 1

        async with async_session_factory() as session:
            row = (
                await session.execute(
                    select(KnowledgeBase).where(KnowledgeBase.tenant_id == tenant_id)
                )
            ).scalar_one()
        assert row.questions == []
        assert row.embedding is not None

    async def test_a_failed_embedding_keeps_the_existing_document(
        self, tenant_id: UUID, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Re-ingest embeds before it deletes, so a provider outage is not data loss."""
        await ingest(tenant_id, "التوصيل", DELIVERY_DOC)

        async def _fail(texts: list[str], **kwargs: Any) -> list[list[float]]:
            raise EmbeddingError("provider down")

        monkeypatch.setattr("app.services.rag.embed_passages", _fail)

        with pytest.raises(EmbeddingError):
            await ingest(tenant_id, "التوصيل", "نص جديد تماماً.")

        async with async_session_factory() as session:
            contents = (
                (
                    await session.execute(
                        select(KnowledgeBase.content).where(
                            KnowledgeBase.tenant_id == tenant_id
                        )
                    )
                )
                .scalars()
                .all()
            )
        assert contents == [DELIVERY_DOC], "the previous version must survive"


class TestSearch:
    """Retrieval against real pgvector."""

    async def test_the_closest_chunk_comes_first(
        self, tenant_id: UUID, query_on_axis_zero
    ) -> None:
        """Results are ordered by similarity, not by insertion."""
        await store_chunk(tenant_id, "بعيد", "بعيد", cosine_vector(0.4))
        await store_chunk(tenant_id, "قريب", DELIVERY_DOC, cosine_vector(1.0))
        await store_chunk(tenant_id, "متوسط", "متوسط", cosine_vector(0.7))

        async with async_session_factory() as session:
            results = await search(session, tenant_id, "التوصيل", min_score=0.2)

        assert [chunk.title for chunk in results] == ["قريب", "متوسط", "بعيد"]
        assert results[0].score > results[1].score > results[2].score
        assert results[0].content == DELIVERY_DOC

    async def test_chunks_below_the_floor_are_dropped(
        self, tenant_id: UUID, query_on_axis_zero
    ) -> None:
        """A weak match is not knowledge, it is material to invent from."""
        await store_chunk(tenant_id, "قريب", DELIVERY_DOC, cosine_vector(0.9))
        await store_chunk(tenant_id, "بعيد", HOURS_DOC, cosine_vector(0.5))

        async with async_session_factory() as session:
            results = await search(session, tenant_id, "التوصيل", min_score=0.8)

        assert [chunk.title for chunk in results] == ["قريب"]

    async def test_the_configured_floor_is_the_default(
        self, tenant_id: UUID, query_on_axis_zero
    ) -> None:
        """The calibrated value applies when the caller does not override it."""
        floor = settings.rag_min_score
        await store_chunk(tenant_id, "فوق", "فوق الحد", cosine_vector(floor + 0.05))
        await store_chunk(tenant_id, "تحت", "تحت الحد", cosine_vector(floor - 0.05))

        async with async_session_factory() as session:
            results = await search(session, tenant_id, "استفسار")

        assert [chunk.title for chunk in results] == ["فوق"]

    async def test_limit_caps_the_results(self, tenant_id: UUID, query_on_axis_zero) -> None:
        """Only the best few chunks are worth the prompt space."""
        for index in range(5):
            await store_chunk(tenant_id, f"مستند {index}", "نص", cosine_vector(1.0))

        async with async_session_factory() as session:
            results = await search(session, tenant_id, "التوصيل", limit=2)

        assert len(results) == 2

    async def test_blank_query_retrieves_nothing(
        self, tenant_id: UUID, query_on_axis_zero
    ) -> None:
        """A blank turn must not spend an embedding call."""
        await store_chunk(tenant_id, "التوصيل", DELIVERY_DOC, cosine_vector(1.0))

        async with async_session_factory() as session:
            assert await search(session, tenant_id, "   ") == []

    async def test_disabled_rag_skips_the_provider(
        self, tenant_id: UUID, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The kill switch must not reach the network at all."""
        monkeypatch.setattr(settings, "rag_enabled", False)

        async def _explode(text: str, **kwargs: Any) -> list[float]:
            raise AssertionError("retrieval is disabled; no embedding call is allowed")

        monkeypatch.setattr("app.services.rag.embed_query", _explode)

        async with async_session_factory() as session:
            assert await search(session, tenant_id, "التوصيل") == []

    async def test_another_tenants_knowledge_is_invisible(
        self, tenant_id: UUID, query_on_axis_zero
    ) -> None:
        """Row-level tenancy: the neighbour's price list must never surface."""
        async with async_session_factory() as session:
            other = Tenant(name="Other", slug=f"other-{uuid4().hex[:8]}", dialect="gulf")
            session.add(other)
            await session.commit()
            other_id = other.id

        try:
            await store_chunk(other_id, "أسعار المنافس", "خصم 50% للجميع", cosine_vector(1.0))
            await store_chunk(tenant_id, "التوصيل", DELIVERY_DOC, cosine_vector(1.0))

            async with async_session_factory() as session:
                results = await search(session, tenant_id, "التوصيل")

            assert [chunk.title for chunk in results] == ["التوصيل"]
        finally:
            async with async_session_factory() as session:
                await session.execute(
                    delete(KnowledgeBase).where(KnowledgeBase.tenant_id == other_id)
                )
                await session.execute(delete(Tenant).where(Tenant.id == other_id))
                await session.commit()

    async def test_a_tenant_with_no_knowledge_gets_an_empty_result(
        self, tenant_id: UUID, query_on_axis_zero
    ) -> None:
        """The common case before any ingestion: retrieve nothing, not an error."""
        async with async_session_factory() as session:
            assert await search(session, tenant_id, "عندكم توصيل؟") == []


class TestReplyUsesKnowledge:
    """The wiring: retrieval has to reach the prompt to matter."""

    @pytest.fixture
    def captured_prompts(self, monkeypatch: pytest.MonkeyPatch) -> list[list[dict[str, str]]]:
        """Record the messages sent to the model and return a canned reply."""
        calls: list[list[dict[str, str]]] = []

        async def _capture(
            messages: list[dict[str, str]], **kwargs: Any
        ) -> CompletionResult:
            calls.append(messages)
            return CompletionResult(text="تم الرد", model="test/model", completion_tokens=3)

        monkeypatch.setattr("app.services.replies.chat_completion", _capture)
        return calls

    async def test_business_facts_reach_the_prompt(
        self, tenant_id: UUID, query_on_axis_zero, captured_prompts
    ) -> None:
        """The exact case that failed live: a question the bot could not answer."""
        await store_chunk(tenant_id, "التوصيل", DELIVERY_DOC, cosine_vector(0.95))
        conversation_id = await seed_conversation(
            tenant_id, ("user", "عندكم توصيل للإسكندرية؟")
        )

        async with async_session_factory() as session:
            await build_reply(session, tenant_id, conversation_id)

        system_prompt = captured_prompts[0][0]["content"]
        assert "35 جنيه" in system_prompt
        assert "60 جنيه" in system_prompt
        assert captured_prompts[0][-1]["content"] == "عندكم توصيل للإسكندرية؟"

    async def test_an_unrelated_question_injects_nothing(
        self, tenant_id: UUID, query_on_axis_zero, captured_prompts
    ) -> None:
        """Below the floor the prompt is untouched — the deflection is the safe answer."""
        await store_chunk(tenant_id, "التوصيل", DELIVERY_DOC, cosine_vector(0.05))
        conversation_id = await seed_conversation(
            tenant_id, ("user", "عايز أحجز تذكرة طيران")
        )

        async with async_session_factory() as session:
            await build_reply(session, tenant_id, conversation_id)

        assert "35 جنيه" not in captured_prompts[0][0]["content"]

    async def test_retrieval_is_keyed_on_the_latest_user_turn(
        self, tenant_id: UUID, query_on_axis_zero, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An earlier turn must not drive the search for the current question."""
        seen: list[str] = []

        async def _record(session, tid, query, **kwargs):
            seen.append(query)
            return []

        monkeypatch.setattr("app.services.replies.search", _record)
        conversation_id = await seed_conversation(
            tenant_id,
            ("user", "السلام عليكم"),
            ("assistant", "وعليكم السلام"),
            ("user", "عندكم توصيل؟"),
        )

        async with async_session_factory() as session:
            await build_reply(session, tenant_id, conversation_id)

        assert seen == ["عندكم توصيل؟"]

    async def test_an_embedding_outage_still_produces_a_reply(
        self, tenant_id: UUID, captured_prompts, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """An answer without business context beats no answer, and the burst is committed."""

        async def _down(text: str, **kwargs: Any) -> list[float]:
            raise EmbeddingError("provider down")

        monkeypatch.setattr("app.services.rag.embed_query", _down)
        conversation_id = await seed_conversation(tenant_id, ("user", "عندكم توصيل؟"))

        async with async_session_factory() as session:
            result = await build_reply(session, tenant_id, conversation_id)

        assert result.text == "تم الرد"
        assert "معلومات موثوقة" not in captured_prompts[0][0]["content"]

    async def test_a_failing_retrieval_query_does_not_lose_the_reply(
        self, tenant_id: UUID, captured_prompts, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A broken search must not take the assistant-message insert with it.

        Without a savepoint the failed statement aborts the transaction, so the
        degraded reply becomes no reply at all — the customer's message is
        stored and nothing is ever sent back.
        """

        async def _broken(session, tid, query, **kwargs):
            await session.execute(text("SELECT 1/0"))

        monkeypatch.setattr("app.services.replies.search", _broken)
        conversation_id = await seed_conversation(tenant_id, ("user", "عندكم توصيل؟"))

        async with async_session_factory() as session:
            result = await build_reply(session, tenant_id, conversation_id)
            # The same session must still be usable, which is the whole point.
            await persist_assistant_message(session, tenant_id, conversation_id, result)

        async with async_session_factory() as session:
            stored = (
                await session.execute(
                    select(Message.role)
                    .where(Message.tenant_id == tenant_id)
                    .order_by(Message.created_at)
                )
            ).scalars().all()
        assert list(stored) == ["user", "assistant"]
