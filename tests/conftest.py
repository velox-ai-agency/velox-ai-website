"""Shared pytest fixtures.

These tests exercise the real stack — the docker compose Postgres and Redis —
because the pipeline's whole job is coordinating those two, and mocking them
would test the mocks rather than the behaviour.

Start the stack first::

    docker compose up -d
    pytest
"""

from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import delete

from app.core.config import settings
from app.core.database import async_session_factory, init_db
from app.core.redis import close_redis, get_redis
from app.main import app
from app.models.conversation import Conversation
from app.models.knowledge_base import KnowledgeBase
from app.models.message import Message
from app.services.llm import CompletionResult
from app.services.tenants import get_or_create_default_tenant

# A chat id no real user will collide with, so cleanup is unambiguous.
TEST_PEER = "555000999"
TEST_CHANNEL = "telegram"

# What the stubbed model "answers" with, so tests can assert on the reply text.
FAKE_REPLY = "أهلاً بيك! تحت أمرك في أي وقت."
FAKE_MODEL = "test/fake-model"


@pytest.fixture
async def tenant_id() -> AsyncIterator[UUID]:
    """Ensure the schema exists and hand back the seeded tenant's id."""
    await init_db()
    async with async_session_factory() as session:
        tenant = await get_or_create_default_tenant(session)
        await session.commit()
        yield tenant.id
    await close_redis()


@pytest.fixture
async def client(tenant_id: UUID) -> AsyncIterator[AsyncClient]:
    """An HTTP client speaking to the ASGI app in-process."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client


@pytest.fixture(autouse=True)
async def clean_state(tenant_id: UUID) -> AsyncIterator[None]:
    """Remove this tenant's buffered messages and rows before and after a test.

    Keys are matched by pattern rather than by exact name so that channel-specific
    buffers (telegram, evolution, whatsapp) are all cleared — leaving an
    evolution key behind makes later tests see a previous test's messages.
    """
    redis = await get_redis()

    async def _purge() -> None:
        async for key in redis.scan_iter(match=f"deb:*:{tenant_id}:*"):
            await redis.delete(key)
        # A queued job outliving its test would fire during a later test's worker
        # run and drain that test's buffer early, so the queue is cleared too.
        # ARQ stores the queue as a sorted set named exactly after the queue.
        await redis.delete(settings.arq_queue_name)
        async for key in redis.scan_iter(match="arq:*"):
            await redis.delete(key)
        async with async_session_factory() as session:
            await session.execute(delete(Message).where(Message.tenant_id == tenant_id))
            await session.execute(
                delete(Conversation).where(Conversation.tenant_id == tenant_id)
            )
            # Knowledge outlives a conversation: a leftover chunk would be
            # retrieved by the next test's reply and silently change its prompt.
            await session.execute(
                delete(KnowledgeBase).where(KnowledgeBase.tenant_id == tenant_id)
            )
            await session.commit()

    await _purge()
    yield
    await _purge()


@pytest.fixture(autouse=True)
def no_ambient_webhook_secret(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the suite as if no webhook secret were configured.

    The secret is a deployment setting, and it is checked before the update is
    parsed. A developer or CI box with TELEGRAM_WEBHOOK_SECRET in .env would
    therefore have every test that posts an update silently rejected — the
    handler returns 200 by design, so the failure surfaces as "nothing was
    buffered" rather than as an auth error, which is a confusing place to end
    up. Pinning it here keeps the pipeline tests testing the pipeline.

    The secret itself stays under test: ``test_webhooks.py`` sets its own value
    and asserts both the accepted and the rejected header.
    """
    monkeypatch.setattr(settings, "telegram_webhook_secret", "")


async def run_worker_once() -> None:
    """Run the ARQ worker in burst mode until the queue is drained."""
    from arq.worker import Worker

    from app.workers.tasks import WorkerSettings

    worker = Worker(
        functions=WorkerSettings.functions,
        redis_settings=WorkerSettings.redis_settings,
        queue_name=WorkerSettings.queue_name,
        burst=True,
        poll_delay=0.5,
    )
    await worker.async_run()


@pytest.fixture(autouse=True)
def stub_llm(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str, str]]:
    """Keep the suite off the network and record what would have been sent.

    Autouse so that no test can accidentally reach a live model provider or channel
    just by running a worker; tests that care about delivery request this
    fixture by name and inspect the returned list of ``(channel, peer, text)``.

    Returns:
        The list delivery calls are appended to.
    """
    sent: list[tuple[str, str, str]] = []

    async def _fake_completion(messages: list[dict[str, str]], **kwargs: Any) -> CompletionResult:
        return CompletionResult(text=FAKE_REPLY, model=FAKE_MODEL, completion_tokens=11)

    async def _fake_send(channel: str, peer: str, text: str, **kwargs: Any) -> bool:
        sent.append((channel, peer, text))
        return True

    # Patched where they are looked up, not where they are defined.
    monkeypatch.setattr("app.services.replies.chat_completion", _fake_completion)
    monkeypatch.setattr("app.workers.tasks.send_reply", _fake_send)
    return sent


def fake_vector(*, axis: int = 0) -> list[float]:
    """A unit vector along one axis, for dictating cosine similarity.

    Two vectors on the same axis score 1.0 against each other, two on different
    axes score 0.0. That is enough to place a stored chunk above or below the
    relevance floor without an embedding model anywhere in the loop.

    Args:
        axis: Which component is 1.0.

    Returns:
        A vector of the configured embedding width.
    """
    values = [0.0] * settings.embedding_dimension
    values[axis] = 1.0
    return values


@pytest.fixture(autouse=True)
def stub_rag_providers(monkeypatch: pytest.MonkeyPatch) -> None:
    """Keep embedding and question-generation calls off the network.

    Autouse for the same reason as ``stub_llm``: retrieval runs inside the reply
    path, so any test that generates a reply would otherwise reach a live
    provider, and ingestion would reach one to generate questions. Patched in
    ``app.services.rag`` because that is where they are looked up — not where
    they are defined.

    Retrieval tests override the query embedding with vectors of their own
    choosing. The generated questions are deliberately fake: what a real model
    would produce for a chunk cannot be known here, and the vector-level effect
    of adding them is measured live by ``scripts/calibrate_retrieval.py``
    rather than asserted against a stub.
    """

    async def _fake_query(text: str, **kwargs: Any) -> list[float]:
        return fake_vector()

    async def _fake_passages(texts: list[str], **kwargs: Any) -> list[list[float]]:
        return [fake_vector() for _ in texts]

    async def _fake_questions(chunk: str, *, title: str, **kwargs: Any) -> list[str]:
        return [f"سؤال عن {title}", f"استفسار بخصوص {title}"]

    monkeypatch.setattr("app.services.rag.embed_query", _fake_query)
    monkeypatch.setattr("app.services.rag.embed_passages", _fake_passages)
    monkeypatch.setattr("app.services.rag.generate_questions", _fake_questions)


async def seed_conversation(tenant_id: UUID, *turns: tuple[str, str]) -> UUID:
    """Create a test conversation and append each ``(role, content)`` turn.

    Each turn is committed on its own, mirroring how the worker writes them: the
    ``created_at`` default is the transaction timestamp, so turns sharing a
    transaction would tie and fall back to an arbitrary id ordering.

    Args:
        tenant_id: Owning tenant.
        turns: The conversation so far, oldest first.

    Returns:
        The new conversation's id.
    """
    async with async_session_factory() as session:
        conversation = Conversation(
            tenant_id=tenant_id, customer_phone=TEST_PEER, channel=TEST_CHANNEL
        )
        session.add(conversation)
        await session.commit()
        conversation_id = conversation.id

    for role, content in turns:
        async with async_session_factory() as session:
            session.add(
                Message(
                    tenant_id=tenant_id,
                    conversation_id=conversation_id,
                    role=role,
                    content=content,
                )
            )
            await session.commit()
    return conversation_id


def telegram_update(text: str, update_id: int, peer: str = TEST_PEER) -> dict[str, Any]:
    """Build a Telegram update payload for an inbound text message."""
    return {
        "update_id": update_id,
        "message": {
            "message_id": update_id,
            "chat": {"id": int(peer), "type": "private"},
            "from": {"id": int(peer), "first_name": "Tester"},
            "text": text,
        },
    }


def evolution_message(text: str, from_me: bool = False, peer: str = TEST_PEER) -> dict[str, Any]:
    """Build an Evolution API messages.upsert payload."""
    return {
        "event": "messages.upsert",
        "instance": "velox_instance",
        "data": {
            "key": {"remoteJid": f"{peer}@s.whatsapp.net", "fromMe": from_me, "id": "ABC123"},
            "pushName": "Tester",
            "message": {"conversation": text},
            "messageType": "conversation",
        },
    }
