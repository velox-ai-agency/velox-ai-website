"""Reply generation and delivery tests.

Covers the two things Phase 3 can get wrong in production: sending the model the
wrong context, and letting a failed model call take down a flush that already
committed the customer's message.
"""

import asyncio
import json
import logging
from collections.abc import AsyncIterator
from typing import Any
from uuid import UUID, uuid4

import httpx
import pytest
from sqlalchemy import select

from app.core.config import settings
from app.core.database import async_session_factory
from app.models.conversation import Conversation
from app.models.message import Message
from app.models.tenant import Tenant
from app.services.debounce import buffer_message
from app.services.llm import CompletionResult, LLMError, chat_completion
from app.services.replies import build_reply, persist_assistant_message
from app.services.transcription import TranscriptionError
from app.workers.tasks import flush_session
from tests.conftest import (
    FAKE_MODEL,
    FAKE_REPLY,
    FAKE_TRANSCRIPT,
    TEST_CHANNEL,
    TEST_PEER,
    buffered_voice,
    evolution_message,
    evolution_voice_message,
    run_worker_once,
    seed_conversation,
    telegram_update,
    telegram_voice_update,
)

DEBOUNCE_WAIT = 3.0
USER_TEXT = "عايز أعرف الأسعار"


@pytest.fixture
async def capture_client(
    monkeypatch: pytest.MonkeyPatch,
) -> AsyncIterator[tuple[httpx.AsyncClient, list[dict[str, Any]]]]:
    """Route the reply path into a recording mock transport.

    This overrides the autouse stub deliberately: these tests exercise the real
    LLM client (fallback chain, request shape) against a mock transport
    rather than a canned completion.

    Yields:
        ``(client, bodies)`` where ``bodies`` collects each request payload.
    """
    bodies: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        bodies.append(json.loads(request.content))
        return httpx.Response(
            200,
            json={
                "model": "captured/model",
                "choices": [{"message": {"role": "assistant", "content": "رد تجريبي"}}],
                "usage": {"prompt_tokens": 20, "completion_tokens": 4},
            },
        )

    client = httpx.AsyncClient(transport=httpx.MockTransport(handler))

    async def _capture(
        messages: list[dict[str, str]],
        *,
        models: list[str] | None = None,
        client: httpx.AsyncClient | None = None,
        **kwargs: Any,
    ) -> CompletionResult:
        return await chat_completion(messages, models=models, client=client or transport)

    transport = client
    monkeypatch.setattr("app.services.replies.chat_completion", _capture)
    yield client, bodies
    await client.aclose()


class TestBuildReply:
    """Assembling the request sent to the model."""

    async def test_system_prompt_precedes_the_conversation(
        self, tenant_id, capture_client
    ) -> None:
        """The model receives the tenant's persona, then the history in order."""
        client, bodies = capture_client
        conversation_id = await seed_conversation(tenant_id, ("user", USER_TEXT))

        async with async_session_factory() as session:
            tenant = await session.get(Tenant, tenant_id)
            result = await build_reply(session, tenant_id, conversation_id, client=client)

        sent = bodies[0]["messages"]
        assert sent[0]["role"] == "system"
        assert tenant.name in sent[0]["content"]
        assert sent[1] == {"role": "user", "content": USER_TEXT}
        assert result.text == "رد تجريبي"
        assert result.completion_tokens == 4

    async def test_previous_turns_are_included(self, tenant_id, capture_client) -> None:
        """A follow-up message arrives with the conversation behind it."""
        client, bodies = capture_client
        conversation_id = await seed_conversation(
            tenant_id,
            ("user", "السلام عليكم"),
            ("assistant", "وعليكم السلام"),
            ("user", "عندكم توصيل؟"),
        )

        async with async_session_factory() as session:
            await build_reply(session, tenant_id, conversation_id, client=client)

        roles = [m["role"] for m in bodies[0]["messages"]]
        assert roles == ["system", "user", "assistant", "user"]

    async def test_tenant_model_override_is_honoured(self, tenant_id, capture_client) -> None:
        """A tenant can pin their own model chain in settings."""
        client, bodies = capture_client
        conversation_id = await seed_conversation(tenant_id, ("user", USER_TEXT))

        async with async_session_factory() as session:
            tenant = await session.get(Tenant, tenant_id)
            tenant.settings = {"models": ["tenant/chosen-model"]}
            await session.commit()
            try:
                await build_reply(session, tenant_id, conversation_id, client=client)
            finally:
                tenant.settings = None
                await session.commit()

        assert bodies[0]["model"] == "tenant/chosen-model"

    async def test_empty_conversation_is_rejected(self, tenant_id, capture_client) -> None:
        """Replying to nothing is a bug, not a request to send to a model."""
        client, bodies = capture_client

        async with async_session_factory() as session:
            with pytest.raises(ValueError):
                await build_reply(session, tenant_id, uuid4(), client=client)

        assert bodies == [], "no model call should happen without context"

    async def test_unknown_tenant_is_rejected(self, capture_client) -> None:
        """A deleted tenant cannot generate replies."""
        client, _ = capture_client

        async with async_session_factory() as session:
            with pytest.raises(LookupError):
                await build_reply(session, uuid4(), uuid4(), client=client)


class TestPersistAssistantMessage:
    """Storing the reply so the next turn has it as context."""

    async def test_reply_and_token_usage_are_stored(self, tenant_id) -> None:
        """The assistant turn is persisted with its token count."""
        conversation_id = await seed_conversation(tenant_id)
        result = CompletionResult(text="أهلاً بيك", model=FAKE_MODEL, completion_tokens=9)

        async with async_session_factory() as session:
            message = await persist_assistant_message(
                session, tenant_id, conversation_id, result
            )

        assert message.id is not None
        assert message.role == "assistant"
        assert message.tokens_used == 9

        async with async_session_factory() as session:
            stored = (
                await session.execute(
                    select(Message).where(
                        Message.conversation_id == conversation_id,
                        Message.role == "assistant",
                    )
                )
            ).scalar_one()
        assert stored.content == "أهلاً بيك"


class TestFlushSessionReplies:
    """The worker's end-to-end behaviour once a burst settles."""

    async def test_burst_gets_a_reply_delivered(self, client, tenant_id, stub_llm) -> None:
        """A debounced burst produces a stored reply and a delivery attempt."""
        await client.post("/webhook/telegram", json=telegram_update("عندكم عرض؟", 60))
        await asyncio.sleep(DEBOUNCE_WAIT)
        await run_worker_once()

        async with async_session_factory() as session:
            messages = (
                (
                    await session.execute(
                        select(Message).where(Message.tenant_id == tenant_id)
                    )
                )
                .scalars()
                .all()
            )

        by_role = {m.role: m for m in messages}
        assert by_role["assistant"].content == FAKE_REPLY
        assert by_role["assistant"].tokens_used == 11
        assert stub_llm == [(TEST_CHANNEL, TEST_PEER, FAKE_REPLY)]

    async def test_whatsapp_jid_peer_survives_a_full_flush(
        self, client, tenant_id, stub_llm
    ) -> None:
        """A WhatsApp peer is a JID, not a bare number, and must persist as one.

        This is the path that broke once: the Telegram tests used a short numeric
        chat id, so nothing exercised a 24-character ``@s.whatsapp.net`` JID
        against the conversation column.
        """
        jid = f"{TEST_PEER}@s.whatsapp.net"
        await client.post("/webhook/evolution", json=evolution_message("عندكم توصيل؟"))
        await asyncio.sleep(DEBOUNCE_WAIT)
        await run_worker_once()

        async with async_session_factory() as session:
            conversation = (
                await session.execute(
                    select(Conversation).where(Conversation.tenant_id == tenant_id)
                )
            ).scalar_one()
            roles = (
                (
                    await session.execute(
                        select(Message.role)
                        .where(Message.tenant_id == tenant_id)
                        .order_by(Message.created_at)
                    )
                )
                .scalars()
                .all()
            )

        assert conversation.customer_phone == jid
        assert conversation.channel == "evolution"
        assert roles == ["user", "assistant"]
        # Delivery goes to the bare number even though the JID is what is stored.
        assert stub_llm == [("evolution", jid, FAKE_REPLY)]

    async def test_llm_failure_is_reported_rather_than_raised(
        self, tenant_id, monkeypatch, stub_llm, caplog
    ) -> None:
        """A dead model chain loses the reply, not the customer's message."""
        async def _boom(messages: list[dict[str, str]], **kwargs: Any) -> CompletionResult:
            raise LLMError("all models failed", [])

        monkeypatch.setattr("app.services.replies.chat_completion", _boom)
        await buffer_message(str(tenant_id), TEST_CHANNEL, TEST_PEER, {"text": USER_TEXT})

        with caplog.at_level(logging.ERROR):
            result = await flush_session({}, str(tenant_id), TEST_CHANNEL, TEST_PEER)

        assert result["status"] == "ok"
        assert result["reply"] == "llm_failed"
        # Only the failure notice. No reply was generated, but the customer has
        # already been told one is coming, so silence now reads as a dead bot.
        assert stub_llm == [(TEST_CHANNEL, TEST_PEER, settings.failure_text)]

        async with async_session_factory() as session:
            roles = (
                (
                    await session.execute(
                        select(Message.role).where(Message.tenant_id == tenant_id)
                    )
                )
                .scalars()
                .all()
            )
        assert roles == ["user"], "the customer's message survives an LLM outage"
        assert any("reply.llm_failed" in record.message for record in caplog.records)

    async def test_unexpected_error_is_contained(self, tenant_id, monkeypatch, stub_llm) -> None:
        """Even a bug in reply generation must not fail the flush job."""
        async def _explode(messages: list[dict[str, str]], **kwargs: Any) -> CompletionResult:
            raise RuntimeError("unexpected bug")

        monkeypatch.setattr("app.services.replies.chat_completion", _explode)
        await buffer_message(str(tenant_id), TEST_CHANNEL, TEST_PEER, {"text": USER_TEXT})

        result = await flush_session({}, str(tenant_id), TEST_CHANNEL, TEST_PEER)

        assert result["reply"] == "error"
        assert stub_llm == [(TEST_CHANNEL, TEST_PEER, settings.failure_text)]

    async def test_delivery_failure_keeps_the_stored_reply(
        self, tenant_id, monkeypatch, stub_llm
    ) -> None:
        """A channel outage is reported but does not discard the generated reply."""
        async def _undeliverable(channel: str, peer: str, text: str, **kwargs: Any) -> bool:
            return False

        monkeypatch.setattr("app.workers.tasks.send_reply", _undeliverable)
        await buffer_message(str(tenant_id), TEST_CHANNEL, TEST_PEER, {"text": USER_TEXT})

        result = await flush_session({}, str(tenant_id), TEST_CHANNEL, TEST_PEER)

        assert result["reply"] == "send_failed"
        assert result["model"] == FAKE_MODEL

        async with async_session_factory() as session:
            content = (
                await session.execute(
                    select(Message.content).where(
                        Message.tenant_id == tenant_id, Message.role == "assistant"
                    )
                )
            ).scalar_one()
        assert content == FAKE_REPLY


class TestPerceivedLatency:
    """The customer must never be left watching silence.

    The model chain takes 30-60s. Against the live bot a customer sent one
    message and saw nothing at all for 34 seconds, which is indistinguishable
    from a bot that is down — that, not the answer quality, was the reported
    problem.
    """

    @staticmethod
    def _slow_reply(seconds: float):
        """A completion that takes long enough for the feedback timers to fire."""

        async def _completion(
            messages: list[dict[str, str]], **kwargs: Any
        ) -> CompletionResult:
            await asyncio.sleep(seconds)
            return CompletionResult(
                text=FAKE_REPLY, model=FAKE_MODEL, completion_tokens=11
            )

        return _completion

    async def test_typing_is_signalled_while_the_model_works(
        self, tenant_id, stub_llm, presence_calls, monkeypatch
    ) -> None:
        """The chat must show activity rather than nothing."""
        monkeypatch.setattr(
            "app.services.replies.chat_completion", self._slow_reply(0.05)
        )
        await buffer_message(str(tenant_id), TEST_CHANNEL, TEST_PEER, {"text": USER_TEXT})
        await flush_session({}, str(tenant_id), TEST_CHANNEL, TEST_PEER)

        assert presence_calls, "no typing signal was sent while the model worked"
        assert presence_calls[0] == (TEST_CHANNEL, TEST_PEER)

    async def test_a_fast_reply_is_not_acknowledged(self, tenant_id, stub_llm) -> None:
        """Feedback must not turn a quick answer into two messages."""
        await buffer_message(str(tenant_id), TEST_CHANNEL, TEST_PEER, {"text": USER_TEXT})
        result = await flush_session({}, str(tenant_id), TEST_CHANNEL, TEST_PEER)

        assert result["reply"] == "sent"
        assert stub_llm == [(TEST_CHANNEL, TEST_PEER, FAKE_REPLY)]

    async def test_a_slow_reply_is_acknowledged_first(
        self, tenant_id, stub_llm, monkeypatch
    ) -> None:
        """A typing indicator is invisible once the chat is closed, so a long
        delay needs a durable signal — and it has to arrive before the answer."""
        monkeypatch.setattr(settings, "acknowledge_after_seconds", 0.05)
        monkeypatch.setattr(
            "app.services.replies.chat_completion", self._slow_reply(0.4)
        )
        await buffer_message(str(tenant_id), TEST_CHANNEL, TEST_PEER, {"text": USER_TEXT})
        result = await flush_session({}, str(tenant_id), TEST_CHANNEL, TEST_PEER)

        assert result["reply"] == "sent"
        assert stub_llm == [
            (TEST_CHANNEL, TEST_PEER, settings.acknowledge_text),
            (TEST_CHANNEL, TEST_PEER, FAKE_REPLY),
        ]

    async def test_the_acknowledgement_is_not_stored_as_a_turn(
        self, tenant_id, stub_llm, monkeypatch
    ) -> None:
        """It is delivery feedback, not something the model said.

        Storing it would feed the model its own placeholder as history on the
        next reply and put words in its mouth about a conversation it never had.
        """
        monkeypatch.setattr(settings, "acknowledge_after_seconds", 0.05)
        monkeypatch.setattr(
            "app.services.replies.chat_completion", self._slow_reply(0.4)
        )
        await buffer_message(str(tenant_id), TEST_CHANNEL, TEST_PEER, {"text": USER_TEXT})
        await flush_session({}, str(tenant_id), TEST_CHANNEL, TEST_PEER)

        # Without this the test passes when no acknowledgement was sent at all,
        # which is the mutation it exists to catch.
        assert stub_llm[0] == (TEST_CHANNEL, TEST_PEER, settings.acknowledge_text)

        async with async_session_factory() as session:
            stored = (
                (
                    await session.execute(
                        select(Message.content).where(Message.tenant_id == tenant_id)
                    )
                )
                .scalars()
                .all()
            )

        assert settings.acknowledge_text not in stored
        assert stored.count(FAKE_REPLY) == 1

    async def test_a_channel_that_never_shows_presence_is_reported(
        self, tenant_id, stub_llm, monkeypatch, caplog
    ) -> None:
        """A typing signal that never lands must not be silent.

        It is invisible in the customer's chat whether or not it works, so
        without a log line the only symptom is the dead silence this whole
        change exists to remove.
        """

        async def _refused(channel: str, peer: str, **kwargs: Any) -> bool:
            return False

        monkeypatch.setattr("app.workers.tasks.send_presence", _refused)
        await buffer_message(str(tenant_id), TEST_CHANNEL, TEST_PEER, {"text": USER_TEXT})

        with caplog.at_level(logging.WARNING):
            result = await flush_session({}, str(tenant_id), TEST_CHANNEL, TEST_PEER)

        assert any("reply.presence_failed" in record.message for record in caplog.records)
        # The reply itself is unaffected: presence is a nicety, not a dependency.
        assert result["reply"] == "sent"
        assert stub_llm == [(TEST_CHANNEL, TEST_PEER, FAKE_REPLY)]

    async def test_a_dead_presence_channel_does_not_break_the_reply(
        self, tenant_id, stub_llm, monkeypatch, caplog
    ) -> None:
        """A channel with no presence API at all must still deliver the answer.

        The exception must also not escape the typing loop: a task that dies
        that way is discarded by the gather in ``flush_session``, which stops
        the retries and reports nothing.
        """

        async def _unsupported(channel: str, peer: str, **kwargs: Any) -> bool:
            raise RuntimeError("channel has no presence concept")

        monkeypatch.setattr("app.workers.tasks.send_presence", _unsupported)
        await buffer_message(str(tenant_id), TEST_CHANNEL, TEST_PEER, {"text": USER_TEXT})

        with caplog.at_level(logging.WARNING):
            result = await flush_session({}, str(tenant_id), TEST_CHANNEL, TEST_PEER)

        assert result["reply"] == "sent"
        assert any("reply.presence_failed" in record.message for record in caplog.records)


class TestVoiceNotes:
    """A customer who speaks must get an answer, not silence.

    Voice notes are a large share of WhatsApp traffic in Egypt. Before this, a
    voice-only burst was combined with ``if m.get("text")``, which filtered the
    whole message out — so the worker persisted an empty user turn and spent the
    full 30-60s chain asking the model to reply to nothing.
    """

    @staticmethod
    async def _only_user_turn(tenant_id) -> Message:
        """The single user turn persisted for this tenant."""
        async with async_session_factory() as session:
            return (
                await session.execute(
                    select(Message).where(
                        Message.tenant_id == tenant_id, Message.role == "user"
                    )
                )
            ).scalar_one()

    async def test_a_telegram_voice_note_reaches_the_model_as_a_turn(
        self, client, tenant_id, stub_llm
    ) -> None:
        """The whole path: webhook, buffer, flush, transcript, reply."""
        await client.post("/webhook/telegram", json=telegram_voice_update())
        await asyncio.sleep(DEBOUNCE_WAIT)
        await run_worker_once()

        user = await self._only_user_turn(tenant_id)
        assert user.content == FAKE_TRANSCRIPT
        assert user.media_type == "voice"
        assert stub_llm == [(TEST_CHANNEL, TEST_PEER, FAKE_REPLY)]

    async def test_a_whatsapp_voice_note_is_fetched_through_evolution(
        self, client, tenant_id, stub_llm, stub_transcription
    ) -> None:
        """Evolution reports voice notes as ``audioMessage``, not ``voice``."""
        await client.post("/webhook/evolution", json=evolution_voice_message())
        await asyncio.sleep(DEBOUNCE_WAIT)
        await run_worker_once()

        user = await self._only_user_turn(tenant_id)
        assert user.content == FAKE_TRANSCRIPT
        assert stub_transcription.calls[0]["channel"] == "evolution"

    async def test_text_and_voice_join_in_arrival_order(
        self, tenant_id, stub_llm
    ) -> None:
        """The transcript takes its place in the burst, not the end of it."""
        await buffer_message(
            str(tenant_id), TEST_CHANNEL, TEST_PEER, {"text": "السلام عليكم"}
        )
        await buffer_message(
            str(tenant_id), TEST_CHANNEL, TEST_PEER, buffered_voice()
        )

        result = await flush_session({}, str(tenant_id), TEST_CHANNEL, TEST_PEER)

        assert result["status"] == "ok"
        user = await self._only_user_turn(tenant_id)
        assert user.content == f"السلام عليكم\n{FAKE_TRANSCRIPT}"
        # The turn was part spoken, so it is recorded as one — the transcript in
        # ``content`` is otherwise indistinguishable from something typed.
        assert user.media_type == "voice"

    async def test_a_typed_message_never_reaches_the_transcriber(
        self, tenant_id, stub_llm, stub_transcription
    ) -> None:
        """Every voice note costs two fetches and a model call. Text costs none."""
        await buffer_message(str(tenant_id), TEST_CHANNEL, TEST_PEER, {"text": USER_TEXT})

        await flush_session({}, str(tenant_id), TEST_CHANNEL, TEST_PEER)

        assert stub_transcription.calls == []
        user = await self._only_user_turn(tenant_id)
        assert user.media_type is None

    async def test_a_failed_transcription_asks_the_customer_to_type(
        self, tenant_id, stub_llm, stub_transcription
    ) -> None:
        """Nothing usable in the burst: say so rather than answer nothing."""
        stub_transcription.error = TranscriptionError("groq transcription HTTP 500")
        await buffer_message(
            str(tenant_id), TEST_CHANNEL, TEST_PEER, buffered_voice()
        )

        result = await flush_session({}, str(tenant_id), TEST_CHANNEL, TEST_PEER)

        assert result["status"] == "no_content"
        assert stub_llm == [(TEST_CHANNEL, TEST_PEER, settings.voice_failed_text)]

        async with async_session_factory() as session:
            stored = (
                (
                    await session.execute(
                        select(Message.content).where(Message.tenant_id == tenant_id)
                    )
                )
                .scalars()
                .all()
            )
        assert stored == [], "an empty turn must not be persisted"

    async def test_a_failed_voice_note_does_not_cost_the_typed_text(
        self, tenant_id, stub_llm, stub_transcription
    ) -> None:
        """One unreadable note in a burst must not discard the rest of it."""
        stub_transcription.error = TranscriptionError("groq transcription HTTP 500")
        await buffer_message(str(tenant_id), TEST_CHANNEL, TEST_PEER, {"text": USER_TEXT})
        await buffer_message(
            str(tenant_id), TEST_CHANNEL, TEST_PEER, buffered_voice()
        )

        result = await flush_session({}, str(tenant_id), TEST_CHANNEL, TEST_PEER)

        assert result["status"] == "ok"
        assert stub_llm == [(TEST_CHANNEL, TEST_PEER, FAKE_REPLY)]
        user = await self._only_user_turn(tenant_id)
        assert user.content == USER_TEXT

    async def test_an_image_alone_is_not_described_as_a_voice_note(
        self, tenant_id, stub_llm, stub_transcription
    ) -> None:
        """The notice has to describe what happened.

        Nothing reads images, so a picture lands in the same empty-burst guard
        as a failed transcript — but telling the customer their voice note was
        inaudible when they sent a photo is a lie about the one thing they know
        for certain.
        """
        peer = f"{TEST_PEER}@s.whatsapp.net"
        await buffer_message(
            str(tenant_id),
            "evolution",
            peer,
            {
                "channel": "evolution",
                "peer": peer,
                "text": "",
                "media_type": "image",
                "raw": {"data": {"key": {"remoteJid": peer, "id": "IMG1"}}},
            },
        )

        result = await flush_session({}, str(tenant_id), "evolution", peer)

        assert result["status"] == "no_content"
        assert stub_llm == [("evolution", peer, settings.unsupported_media_text)]
        assert stub_transcription.calls == []

    async def test_typing_is_signalled_before_transcription_starts(
        self, tenant_id, stub_llm, presence_calls, monkeypatch
    ) -> None:
        """Fetching a voice note is on the customer's clock, so it is covered.

        It is two network round-trips before the model is even called, and that
        time lands on top of the 30-60s chain — silence the customer would
        otherwise spend watching nothing, which is the exact problem the
        feedback exists to solve.
        """
        seen_at_entry: list[bool] = []

        async def _recording(message: dict[str, Any], **kwargs: Any) -> str:
            seen_at_entry.append(bool(presence_calls))
            return FAKE_TRANSCRIPT

        monkeypatch.setattr("app.workers.tasks.transcribe", _recording)
        await buffer_message(
            str(tenant_id), TEST_CHANNEL, TEST_PEER, buffered_voice()
        )

        await flush_session({}, str(tenant_id), TEST_CHANNEL, TEST_PEER)

        assert seen_at_entry == [True], (
            "transcription started before the customer was shown any activity"
        )
