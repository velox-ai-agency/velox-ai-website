"""Shared pytest fixtures.

These tests exercise the real stack — the docker compose Postgres and Redis —
because the pipeline's whole job is coordinating those two, and mocking them
would test the mocks rather than the behaviour.

Start the stack first::

    docker compose up -d
    pytest

The suite must never touch what a running bot is using, and it did: it deletes
conversations and the knowledge base for the tenant it runs as, and it shares an
ARQ queue with any live worker, which let a live worker execute test jobs with
real channel sends. Both are now prevented structurally rather than by asking
the developer to remember — see ``_refuse_to_run_against_live_data``.
"""

import os
import re

# Isolated Redis database for the suite. Buffers, the ARQ queue and tenant
# bindings all live in Redis, so one override separates all three from a running
# app at once. This must happen BEFORE anything imports ``app``: ``config.py``
# builds its Settings singleton at import time, and ``app.workers.tasks`` bakes
# ``settings.redis_url`` into ``WorkerSettings.redis_settings`` at import too.
TEST_REDIS_DB = 15

# The tenant the suite runs as. Deliberately not the slug in .env: cleanup
# deletes every Message, Conversation and KnowledgeBase row for whichever tenant
# resolves here, so pointing it at the live tenant destroys real conversations
# and any ingested business knowledge.
TEST_TENANT_SLUG = "pytest-tenant"


def _isolated_redis_url() -> str:
    """Point Redis at a database the running app does not use."""
    base = os.environ.get("REDIS_URL", "redis://localhost:6379/0")
    if not re.search(r"/\d+$", base):
        base = f"{base}/0"
    return re.sub(r"/\d+$", f"/{TEST_REDIS_DB}", base)


os.environ["REDIS_URL"] = _isolated_redis_url()

from collections.abc import AsyncIterator  # noqa: E402
from typing import Any  # noqa: E402
from uuid import UUID  # noqa: E402

import pytest  # noqa: E402
from httpx import ASGITransport, AsyncClient  # noqa: E402
from sqlalchemy import delete  # noqa: E402

from app.core.config import settings  # noqa: E402

# Session-wide, not monkeypatched per test: the guard below is session-scoped and
# would otherwise inspect the live slug before a function-scoped override landed.
settings.default_tenant_slug = TEST_TENANT_SLUG

from app.core.database import async_session_factory, init_db  # noqa: E402
from app.core.redis import close_redis, get_redis  # noqa: E402
from app.main import app  # noqa: E402
from app.models.conversation import Conversation  # noqa: E402
from app.models.document import Document  # noqa: E402
from app.models.knowledge_base import KnowledgeBase  # noqa: E402
from app.models.message import Message  # noqa: E402
from app.models.tenant import Tenant  # noqa: E402
from app.services.llm import CompletionResult  # noqa: E402
from app.services.tenants import get_or_create_default_tenant  # noqa: E402

# A chat id no real user will collide with, so cleanup is unambiguous.
TEST_PEER = "555000999"
TEST_CHANNEL = "telegram"

# What the stubbed model "answers" with, so tests can assert on the reply text.
FAKE_REPLY = "أهلاً بيك! تحت أمرك في أي وقت."
FAKE_MODEL = "test/fake-model"

# What the stubbed transcriber "hears". A question rather than a pleasantry, so
# a test asserting the transcript reached the model as the user's turn is
# asserting on something that only a transcript could have put there.
FAKE_TRANSCRIPT = "عايز أعرف مواعيد العمل"


@pytest.fixture(scope="session", autouse=True)
def _refuse_to_run_against_live_data() -> None:
    """Abort the session if the isolation above did not take effect.

    The isolation is set up by import-time side effects, which is exactly the
    kind of thing a refactor can quietly undo — and the failure mode is silent
    destruction of whatever the running bot has stored. Asserting here turns
    that into a loud stop before a single test runs.
    """
    from app.core.config import settings

    if not settings.redis_url.endswith(f"/{TEST_REDIS_DB}"):
        pytest.exit(
            f"refusing to run: Redis is {settings.redis_url!r}, not database "
            f"{TEST_REDIS_DB}. The test suite would share a queue and buffers "
            f"with any running worker.",
            returncode=1,
        )
    if settings.default_tenant_slug != TEST_TENANT_SLUG:
        pytest.exit(
            f"refusing to run: default_tenant_slug is "
            f"{settings.default_tenant_slug!r}, so cleanup would delete live "
            f"data. Import-time isolation in conftest.py did not apply.",
            returncode=1,
        )


@pytest.fixture
async def tenant_id() -> AsyncIterator[UUID]:
    """Ensure the schema exists and hand back the seeded test tenant's id."""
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


# Portal links are signed with the application secret. The suite signs with a
# fixed 32+ character value so issuing never refuses, applied by monkeypatch so
# it never outlives a test.
TEST_PORTAL_SECRET = "pytest-portal-secret-0123456789abcdef"


@pytest.fixture
async def portal_token(
    tenant_id: UUID, monkeypatch: pytest.MonkeyPatch
) -> AsyncIterator[str]:
    """A valid signed portal token for the test tenant."""
    from app.models.tenant import Tenant
    from app.portal.tokens import ensure_portal_salt, issue_token

    monkeypatch.setattr(settings, "secret_key", TEST_PORTAL_SECRET)
    async with async_session_factory() as session:
        tenant = await session.get(Tenant, tenant_id)
        assert tenant is not None
        salt = await ensure_portal_salt(session, tenant)
    yield issue_token(tenant_id, salt)


@pytest.fixture
async def other_tenant(tenant_id: UUID) -> AsyncIterator[tuple[UUID, str]]:
    """A second tenant with its own portal salt, for isolation tests.

    Yields ``(tenant_id, portal_salt)``. Tenant A's token must not be able to
    read, edit or even confirm the existence of this tenant's data — deleting
    the tenant row cascades to everything it owns, so cleanup is one delete.
    """
    from app.models.tenant import Tenant
    from app.portal.tokens import ensure_portal_salt
    from app.services.tenants import get_or_create_tenant

    async with async_session_factory() as session:
        tenant = await get_or_create_tenant(
            session, "pytest-other-tenant", name="Tenant B"
        )
        await session.commit()
        tenant_id_b = tenant.id
        salt = await ensure_portal_salt(session, tenant)
    yield tenant_id_b, salt
    async with async_session_factory() as session:
        tenant_b = await session.get(Tenant, tenant_id_b)
        if tenant_b is not None:
            await session.delete(tenant_b)
            await session.commit()


@pytest.fixture(autouse=True)
async def clean_state(tenant_id: UUID) -> AsyncIterator[None]:
    """Remove this tenant's buffered messages and rows before and after a test.

    Keys are matched by pattern rather than by exact name so that channel-specific
    buffers (telegram, evolution, whatsapp) are all cleared — leaving an
    evolution key behind makes later tests see a previous test's messages.

    Every Redis key here lives in the suite's own database (see
    ``TEST_REDIS_DB``), so clearing broadly cannot reach a running app.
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
        # Cached channel bindings outlive a test and would silently redirect a
        # later test's tenant lookup to the previous tenant.
        async for key in redis.scan_iter(match="tenant:bind:*"):
            await redis.delete(key)
        # Portal test-box rate-limit counters outlive a test and would make a
        # later test's first question look like the budget is already spent.
        async for key in redis.scan_iter(match="portal:*"):
            await redis.delete(key)
        async with async_session_factory() as session:
            # Portal tests mutate the tenant row itself — name, dialect,
            # portal_salt (a rotation test), is_active (a deactivation test) —
            # and those commits outlive the test. Without this reset every
            # later test inherits a rotated salt or a deactivated tenant and
            # fails with an order-dependent 403 that points nowhere.
            #
            # settings is reset for the same reason and one more: it carries
            # the bot's welcome text and services menu, so a leftover menu
            # would hand the next test a keyboard it never configured and a
            # green result that means nothing.
            tenant = await session.get(Tenant, tenant_id)
            if tenant is not None:
                tenant.name = "Default Workspace"
                tenant.dialect = "egyptian"
                tenant.portal_salt = ""
                tenant.is_active = True
                tenant.settings = None
            await session.execute(delete(Message).where(Message.tenant_id == tenant_id))
            await session.execute(
                delete(Conversation).where(Conversation.tenant_id == tenant_id)
            )
            # Documents outlive a conversation too: a leftover draft or
            # published row would be edited by the next test's portal request
            # or feed its retrieval prompt.
            await session.execute(
                delete(Document).where(Document.tenant_id == tenant_id)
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

    Both channels are pinned, for the same reason. Evolution's secret is the
    more likely of the two to be set locally, since its webhook has no
    authentication of its own and setting it is the documented deployment step.

    The secrets themselves stay under test: ``test_webhooks.py`` sets its own
    values and asserts both the accepted and the rejected header.
    """
    monkeypatch.setattr(settings, "telegram_webhook_secret", "")
    monkeypatch.setattr(settings, "evolution_webhook_secret", "")


@pytest.fixture(autouse=True)
def no_ambient_channel_pin(monkeypatch: pytest.MonkeyPatch) -> None:
    """Run the suite as if no channel were pinned to a tenant.

    ``telegram_tenant_slug`` names the tenant this deployment's bot answers
    for, and it is set in ``.env`` — which the suite loads. Left in place, every
    Telegram test would resolve to that **live** tenant: the assertions would
    fail, and worse, the buffers they write would land in the running bot's
    Redis keyspace. The same reasoning as the secrets above, with a sharper
    failure mode than a rejected webhook.

    ``tests/test_tenant_resolution.py`` sets the value itself; nothing else
    should depend on it.
    """
    monkeypatch.setattr(settings, "telegram_tenant_slug", "")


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


@pytest.fixture
def presence_calls() -> list[tuple[str, str]]:
    """Typing signals recorded by ``stub_llm``.

    Requested by name in the tests that assert on perceived-latency behaviour;
    it exists as its own fixture so that widening ``stub_llm``'s return value
    did not have to break the tests already asserting on deliveries.
    """
    return []


@pytest.fixture
def sent_markup() -> list[dict[str, Any]]:
    """The full delivery calls recorded by ``stub_llm``, keyboards included.

    ``stub_llm`` itself stays a list of ``(channel, peer, text)`` triples
    because a dozen tests assert on exactly that. This is the same stream with
    the ``reply_markup`` kept, for the tests that care whether a keyboard was
    attached — which the triple throws away.
    """
    return []


@pytest.fixture
def callback_queries() -> list[str]:
    """Callback ids acknowledged by the worker, recorded by ``stub_worker_network``."""
    return []


@pytest.fixture(autouse=True)
def stub_llm(
    monkeypatch: pytest.MonkeyPatch,
    presence_calls: list[tuple[str, str]],
    sent_markup: list[dict[str, Any]],
) -> list[tuple[str, str, str]]:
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
        sent_markup.append(
            {
                "channel": channel,
                "peer": peer,
                "text": text,
                "reply_markup": kwargs.get("reply_markup"),
            }
        )
        return True

    async def _fake_presence(channel: str, peer: str, **kwargs: Any) -> bool:
        presence_calls.append((channel, peer))
        return True

    # Patched where they are looked up, not where they are defined.
    monkeypatch.setattr("app.services.replies.chat_completion", _fake_completion)
    monkeypatch.setattr("app.workers.tasks.send_reply", _fake_send)
    monkeypatch.setattr("app.workers.tasks.send_presence", _fake_presence)
    return sent


@pytest.fixture(autouse=True)
def stub_worker_network(
    monkeypatch: pytest.MonkeyPatch, callback_queries: list[str]
) -> None:
    """Keep the worker's non-reply Telegram calls off the network.

    Acknowledging a button tap is a real ``answerCallbackQuery`` to
    api.telegram.org. Without this, any test that runs a worker over a tapped
    menu would post to the live bot with the token from ``.env`` — the same
    reason ``stub_llm`` exists, for the one call it does not cover.
    """

    async def _fake_answer(callback_id: str, **kwargs: Any) -> bool:
        callback_queries.append(callback_id)
        return True

    monkeypatch.setattr("app.workers.tasks.answer_callback_query", _fake_answer)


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


class TranscriptionStub:
    """Configurable stand-in for ``app.services.transcription.transcribe``.

    Attributes:
        transcript: What the next voice note "says".
        error: When set, transcription raises it instead of returning a
            transcript.
        calls: Every buffered message handed to the stub, in call order. A
            text-only burst leaving this empty is the assertion that nothing
            reaches the provider for a customer who typed.
    """

    def __init__(self) -> None:
        self.transcript = FAKE_TRANSCRIPT
        self.error: Exception | None = None
        self.calls: list[dict[str, Any]] = []

    async def __call__(
        self, message: dict[str, Any], **kwargs: Any
    ) -> str:
        self.calls.append(message)
        if self.error is not None:
            raise self.error
        return self.transcript


@pytest.fixture(autouse=True)
def stub_transcription(monkeypatch: pytest.MonkeyPatch) -> TranscriptionStub:
    """Keep voice-note transcription off the network.

    Autouse for the same reason as ``stub_llm``: transcription runs inside the
    flush path, so any test that sends a voice note would otherwise fetch media
    from Telegram or Evolution and post it to Groq for real. Patched in
    ``app.workers.tasks`` because that is where it is looked up, not where it is
    defined.

    Only the worker's reference is replaced. ``tests/test_transcription.py``
    exercises the real function against a mock transport, which is the only way
    to test the request it builds.

    Returns:
        The stub, which tests reconfigure or inspect.
    """
    stub = TranscriptionStub()
    monkeypatch.setattr("app.workers.tasks.transcribe", stub)
    return stub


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


def telegram_callback_update(
    data: str,
    update_id: int = 90,
    peer: str = TEST_PEER,
    callback_id: str = "CALLBACK-1",
) -> dict[str, Any]:
    """Build a Telegram update payload for a menu button tap.

    Shaped like the real thing: a ``callback_query`` with its own ``id``, the
    message the keyboard is attached to, and the ``data`` the button carried.
    """
    return {
        "update_id": update_id,
        "callback_query": {
            "id": callback_id,
            "from": {"id": int(peer), "first_name": "Tester"},
            "message": {
                "message_id": update_id,
                "chat": {"id": int(peer), "type": "private"},
                "text": "أهلاً",
            },
            "data": data,
        },
    }


async def queued_jobs() -> list[dict[str, Any]]:
    """The jobs waiting in the ARQ queue, in due order.

    Reads the queue directly rather than running a worker, so a test can assert
    on what the webhook decided to schedule without also doing the work.

    Two pieces of ARQ's storage are needed, which is why this does not simply
    read the sorted set: the queue holds job *ids* scored by when each becomes
    due (in milliseconds), and each payload lives under its own key, pickled.
    ``arq.jobs.Job`` is asked to deserialize rather than unpickling by hand —
    the payload format is ARQ's, not ours.

    Returns:
        One dict per pending job, with ``function``, ``args`` and ``due_ms``.
        Entries that cannot be read are skipped rather than failing the
        assertion that asked for them.
    """
    from arq.jobs import Job

    from app.core.arq import get_arq_pool

    pool = await get_arq_pool()
    redis = await get_redis()
    jobs: list[dict[str, Any]] = []

    pending = await redis.zrange(settings.arq_queue_name, 0, -1, withscores=True)
    for job_id, due_ms in pending:
        info = await Job(
            job_id, redis=pool, _queue_name=settings.arq_queue_name
        ).info()
        if info is None:
            continue
        jobs.append(
            {
                "function": info.function,
                "args": list(info.args),
                "due_ms": due_ms,
            }
        )
    return jobs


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


def telegram_voice_update(
    update_id: int = 70,
    peer: str = TEST_PEER,
    file_id: str = "VOICE-FILE-ID",
    mime_type: str = "audio/ogg",
) -> dict[str, Any]:
    """Build a Telegram update payload for an inbound voice note.

    Carries no ``text`` key at all, exactly as Telegram sends it — that absence
    is what reduced a voice note to an empty turn before transcription existed.
    """
    return {
        "update_id": update_id,
        "message": {
            "message_id": update_id,
            "chat": {"id": int(peer), "type": "private"},
            "from": {"id": int(peer), "first_name": "Tester"},
            "voice": {
                "file_id": file_id,
                "file_unique_id": "AQAD-voice-unique",
                "duration": 4,
                "mime_type": mime_type,
                "file_size": 12345,
            },
        },
    }


def evolution_voice_message(
    message_id: str = "VOICE123", peer: str = TEST_PEER
) -> dict[str, Any]:
    """Build an Evolution API payload for an inbound WhatsApp voice note."""
    return {
        "event": "messages.upsert",
        "instance": "velox_instance",
        "data": {
            "key": {
                "remoteJid": f"{peer}@s.whatsapp.net",
                "fromMe": False,
                "id": message_id,
            },
            "pushName": "Tester",
            "message": {
                "audioMessage": {
                    "url": "https://mmg.whatsapp.net/d/fake.enc",
                    "mimetype": "audio/ogg; codecs=opus",
                    "fileLength": "12345",
                    "seconds": 4,
                    "ptt": True,
                }
            },
            "messageType": "audioMessage",
        },
    }


def buffered_voice(
    channel: str = TEST_CHANNEL, peer: str = TEST_PEER
) -> dict[str, Any]:
    """A voice message as the webhook would have buffered it.

    Built from the same payload builders the webhook tests post, so the ``raw``
    block the transcriber reads is shaped exactly as production shapes it. A
    hand-written stub here would let the two drift apart with nothing to catch
    it, since the transcriber's own tests stub the payload anyway.

    Args:
        channel: ``telegram`` or ``evolution``.
        peer: Channel-side user id.

    Returns:
        The buffered message dict, ready for ``buffer_message``.
    """
    if channel == "telegram":
        raw: dict[str, Any] = telegram_voice_update(peer=peer)["message"]
        message_id = str(raw["message_id"])
    else:
        raw = evolution_voice_message(peer=peer)
        # Evolution addresses the customer by JID, and that is what the webhook
        # buffers as the peer — not the bare number.
        peer = raw["data"]["key"]["remoteJid"]
        message_id = raw["data"]["key"]["id"]

    return {
        "channel": channel,
        "peer": peer,
        "text": "",
        "message_id": message_id,
        "media_type": "voice",
        "raw": raw,
    }
