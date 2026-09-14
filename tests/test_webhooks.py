"""Webhook contract tests.

The rule these defend: a webhook always answers HTTP 200. Platforms retry
non-200s and disable endpoints that keep failing, so a crash here costs the
tenant its channel — not just one message.
"""

import pytest

import app.services.debounce as debounce_module
from app.core.redis import get_redis
from app.services.commands import HANDLE_COMMAND_TASK, HANDLE_MENU_TAP_TASK
from app.services.debounce import FLUSH_TASK_NAME
from tests.conftest import (
    TEST_CHANNEL,
    TEST_PEER,
    evolution_message,
    queued_jobs,
    telegram_callback_update,
    telegram_update,
)


class TestTelegramWebhook:
    """Telegram endpoint behaviour."""

    async def test_valid_message_returns_200(self, client) -> None:
        """A well-formed update is accepted."""
        response = await client.post("/webhook/telegram", json=telegram_update("hello", 1))
        assert response.status_code == 200

    async def test_message_is_buffered_not_persisted(self, client, tenant_id) -> None:
        """Ingestion buffers for debouncing; persistence belongs to the worker."""
        await client.post("/webhook/telegram", json=telegram_update("hello", 2))

        redis = await get_redis()
        buffered = await redis.lrange(f"deb:msgs:{tenant_id}:{TEST_CHANNEL}:{TEST_PEER}", 0, -1)
        assert len(buffered) == 1

    async def test_malformed_json_returns_200(self, client) -> None:
        """Garbage bodies must not produce a 500."""
        response = await client.post(
            "/webhook/telegram",
            content=b"not json at all",
            headers={"Content-Type": "application/json"},
        )
        assert response.status_code == 200

    async def test_unrelated_update_returns_200(self, client) -> None:
        """Updates with nothing actionable are acknowledged, not rejected."""
        response = await client.post("/webhook/telegram", json={"update_id": 5})
        assert response.status_code == 200

    async def test_redis_outage_still_returns_200(self, client) -> None:
        """A Redis failure degrades to dropping the message, never to a non-200."""
        original = debounce_module.get_redis

        async def _redis_down():
            raise ConnectionError("simulated redis outage")

        debounce_module.get_redis = _redis_down
        try:
            response = await client.post(
                "/webhook/telegram", json=telegram_update("during outage", 6)
            )
        finally:
            debounce_module.get_redis = original

        assert response.status_code == 200

    async def test_a_voice_note_is_buffered_without_any_text(self, client, tenant_id) -> None:
        """The one attachment that is buffered with no text at all.

        Transcription happens in the worker, so the note has to reach the buffer
        empty. The media guard in the extraction is what distinguishes this from
        a captionless photo, which has no path to text and is dropped.
        """
        await client.post(
            "/webhook/telegram",
            json={
                "update_id": 9,
                "message": {
                    "message_id": 9,
                    "chat": {"id": int(TEST_PEER), "type": "private"},
                    "voice": {"file_id": "VOICE-1", "duration": 3, "mime_type": "audio/ogg"},
                },
            },
        )

        redis = await get_redis()
        assert await redis.llen(f"deb:msgs:{tenant_id}:{TEST_CHANNEL}:{TEST_PEER}") == 1

    async def test_wrong_secret_is_dropped_but_acknowledged(
        self, client, tenant_id, monkeypatch
    ) -> None:
        """A bad shared secret discards the update without leaking a 401."""
        from app.core.config import settings

        monkeypatch.setattr(settings, "telegram_webhook_secret", "expected-secret")
        response = await client.post(
            "/webhook/telegram",
            json=telegram_update("forged", 7),
            headers={"X-Telegram-Bot-Api-Secret-Token": "wrong"},
        )

        assert response.status_code == 200
        redis = await get_redis()
        assert await redis.llen(f"deb:msgs:{tenant_id}:{TEST_CHANNEL}:{TEST_PEER}") == 0

    async def test_correct_secret_is_accepted(self, client, tenant_id, monkeypatch) -> None:
        """The configured secret lets the update through."""
        from app.core.config import settings

        monkeypatch.setattr(settings, "telegram_webhook_secret", "expected-secret")
        response = await client.post(
            "/webhook/telegram",
            json=telegram_update("genuine", 8),
            headers={"X-Telegram-Bot-Api-Secret-Token": "expected-secret"},
        )

        assert response.status_code == 200
        redis = await get_redis()
        assert await redis.llen(f"deb:msgs:{tenant_id}:{TEST_CHANNEL}:{TEST_PEER}") == 1


class TestEvolutionWebhook:
    """Evolution API (WhatsApp) endpoint behaviour."""

    async def test_inbound_message_is_buffered(self, client, tenant_id) -> None:
        """A normal inbound WhatsApp message is accepted and buffered."""
        response = await client.post("/webhook/evolution", json=evolution_message("مرحبا"))

        assert response.status_code == 200
        redis = await get_redis()
        buffered = await redis.lrange(
            f"deb:msgs:{tenant_id}:evolution:{TEST_PEER}@s.whatsapp.net", 0, -1
        )
        assert len(buffered) == 1

    async def test_own_outgoing_message_is_ignored(self, client, tenant_id) -> None:
        """Messages the bot itself sent must never be echoed back to the model."""
        response = await client.post(
            "/webhook/evolution", json=evolution_message("our own reply", from_me=True)
        )

        assert response.status_code == 200
        redis = await get_redis()
        assert await redis.llen(f"deb:msgs:{tenant_id}:evolution:{TEST_PEER}@s.whatsapp.net") == 0

    async def test_malformed_payload_returns_200(self, client) -> None:
        """A structurally invalid payload is still acknowledged."""
        response = await client.post("/webhook/evolution", json={"event": "messages.upsert"})
        assert response.status_code == 200

    async def test_wrong_secret_is_dropped_but_acknowledged(
        self, client, tenant_id, monkeypatch
    ) -> None:
        """A forged inbound message must not reach the buffer.

        Evolution authenticates nothing on its own, so this header is the only
        thing separating a real customer message from anyone who has the URL.
        """
        from app.core.config import settings

        monkeypatch.setattr(settings, "evolution_webhook_secret", "expected-secret")
        response = await client.post(
            "/webhook/evolution",
            json=evolution_message("forged"),
            headers={"X-Webhook-Secret": "wrong"},
        )

        assert response.status_code == 200
        redis = await get_redis()
        assert (
            await redis.llen(f"deb:msgs:{tenant_id}:evolution:{TEST_PEER}@s.whatsapp.net")
            == 0
        )

    async def test_missing_secret_header_is_dropped(self, client, tenant_id, monkeypatch) -> None:
        """Absent is not the same as correct: a forger simply omits the header."""
        from app.core.config import settings

        monkeypatch.setattr(settings, "evolution_webhook_secret", "expected-secret")
        response = await client.post("/webhook/evolution", json=evolution_message("forged"))

        assert response.status_code == 200
        redis = await get_redis()
        assert (
            await redis.llen(f"deb:msgs:{tenant_id}:evolution:{TEST_PEER}@s.whatsapp.net")
            == 0
        )

    async def test_correct_secret_is_accepted(self, client, tenant_id, monkeypatch) -> None:
        """The configured secret lets a genuine message through."""
        from app.core.config import settings

        monkeypatch.setattr(settings, "evolution_webhook_secret", "expected-secret")
        response = await client.post(
            "/webhook/evolution",
            json=evolution_message("مرحبا"),
            headers={"X-Webhook-Secret": "expected-secret"},
        )

        assert response.status_code == 200
        redis = await get_redis()
        assert (
            await redis.llen(f"deb:msgs:{tenant_id}:evolution:{TEST_PEER}@s.whatsapp.net")
            == 1
        )

    def test_the_secret_comparison_survives_non_ascii(self) -> None:
        """The comparison must not raise on a value a real request can carry.

        ``secrets.compare_digest`` rejects str that is not ASCII-only. Starlette
        decodes header bytes as latin-1, so a client sending UTF-8 turns into a
        non-ASCII str here — and this call sits inside the route's broad except,
        where the raise becomes a generic "webhook failed" and a dropped
        message. Tested directly rather than over HTTP: httpx encodes header
        values as latin-1, so the request would fail in the client before it
        ever reached the route.
        """
        from app.api.webhooks import _secret_ok

        assert _secret_ok("مفتاح-سري", "مفتاح-سري") is True
        assert _secret_ok("café", "café") is True
        assert _secret_ok("café", "cafe") is False
        assert _secret_ok(None, "secret") is False
        assert _secret_ok("", "secret") is False

    async def test_an_unset_secret_leaves_the_endpoint_open(
        self, client, tenant_id, monkeypatch
    ) -> None:
        """Documents the default rather than asserting it is a good idea.

        An unset secret skips the check, matching how the Telegram route has
        always behaved, so a half-configured deployment still receives messages
        instead of silently dropping them. The application logs a warning at
        startup; this test is what makes that behaviour a decision on record.
        """
        from app.core.config import settings

        monkeypatch.setattr(settings, "evolution_webhook_secret", "")
        response = await client.post("/webhook/evolution", json=evolution_message("مرحبا"))

        assert response.status_code == 200
        redis = await get_redis()
        assert (
            await redis.llen(f"deb:msgs:{tenant_id}:evolution:{TEST_PEER}@s.whatsapp.net")
            == 1
        )


class TestCommandRouting:
    """Commands take a different path through the webhook than messages do."""

    async def test_start_is_queued_and_never_buffered(self, client, tenant_id) -> None:
        """The regression that matters most in this file.

        ``/start`` used to be buffered as ordinary text and answered by the
        model, so the first thing most visitors send cost a full model call and
        half a minute to answer the literal string ``/start``. The buffer being
        empty is the assertion; the queued job is what proves the message was
        not simply lost.
        """
        response = await client.post(
            "/webhook/telegram", json=telegram_update("/start", 100)
        )
        assert response.status_code == 200

        redis = await get_redis()
        assert (
            await redis.llen(f"deb:msgs:{tenant_id}:{TEST_CHANNEL}:{TEST_PEER}") == 0
        )

        jobs = await queued_jobs()
        assert [job["function"] for job in jobs] == [HANDLE_COMMAND_TASK]
        assert jobs[0]["args"] == [str(tenant_id), TEST_CHANNEL, TEST_PEER, "start"]

    async def test_a_group_command_with_the_bot_suffix_is_recognised(
        self, client, tenant_id
    ) -> None:
        """Telegram appends ``@botname`` in groups, where ``/start`` is not
        even shown in the command menu until the bot is addressed."""
        await client.post(
            "/webhook/telegram",
            json=telegram_update("/start@velox_ai_bot0_bot", 101),
        )
        redis = await get_redis()
        assert await redis.llen(f"deb:msgs:{tenant_id}:{TEST_CHANNEL}:{TEST_PEER}") == 0

    async def test_an_unrecognised_command_still_reaches_the_model(
        self, client, tenant_id
    ) -> None:
        """A customer who types a slash must not be met with silence.

        ``/foo`` is not a command this bot has an answer for, so it goes to the
        reply path like any other text rather than being dropped.
        """
        await client.post("/webhook/telegram", json=telegram_update("/foo", 102))

        redis = await get_redis()
        assert await redis.llen(f"deb:msgs:{tenant_id}:{TEST_CHANNEL}:{TEST_PEER}") == 1
        # The debounce job, and no command job — the buffer is what proves it
        # went to the reply path, and this is what proves it did not also go
        # to the command path.
        jobs = await queued_jobs()
        assert [job["function"] for job in jobs] == [FLUSH_TASK_NAME]

    async def test_a_photo_captioned_start_is_still_a_photo(
        self, client, tenant_id
    ) -> None:
        """Media is excluded, deliberately.

        A photo sent with the caption ``/start`` is a photo. Treating it as a
        command would answer a greeting and discard the image the customer
        actually sent.

        This is the case the extraction has to report honestly: ``media_type``
        used to be set from voice and audio alone, so a captioned photo arrived
        looking like plain text and the guard did nothing.
        """
        await client.post(
            "/webhook/telegram",
            json={
                "update_id": 103,
                "message": {
                    "message_id": 103,
                    "chat": {"id": int(TEST_PEER), "type": "private"},
                    "from": {"id": int(TEST_PEER), "first_name": "Tester"},
                    "caption": "/start",
                    "photo": [{"file_id": "PHOTO-1", "width": 90, "height": 90}],
                },
            },
        )

        redis = await get_redis()
        assert await redis.llen(f"deb:msgs:{tenant_id}:{TEST_CHANNEL}:{TEST_PEER}") == 1
        jobs = await queued_jobs()
        assert [job["function"] for job in jobs] == [FLUSH_TASK_NAME]

    async def test_an_uncaptioned_photo_is_still_dropped(
        self, client, tenant_id
    ) -> None:
        """Unchanged by the attachment handling: there is nothing to answer.

        Buffering it would hand the model an empty turn.
        """
        await client.post(
            "/webhook/telegram",
            json={
                "update_id": 104,
                "message": {
                    "message_id": 104,
                    "chat": {"id": int(TEST_PEER), "type": "private"},
                    "photo": [{"file_id": "PHOTO-2", "width": 90, "height": 90}],
                },
            },
        )

        redis = await get_redis()
        assert await redis.llen(f"deb:msgs:{tenant_id}:{TEST_CHANNEL}:{TEST_PEER}") == 0
        assert await queued_jobs() == []

    async def test_whatsapp_commands_are_routed_too(self, client, tenant_id) -> None:
        """A WhatsApp customer typing /start gets the same menu.

        It arrives as text rather than as buttons — Evolution has no inline
        keyboard here — but it must not be answered by the model either.
        """
        jid = f"{TEST_PEER}@s.whatsapp.net"
        await client.post("/webhook/evolution", json=evolution_message("/start"))

        redis = await get_redis()
        assert await redis.llen(f"deb:msgs:{tenant_id}:evolution:{jid}") == 0

        jobs = await queued_jobs()
        assert [job["function"] for job in jobs] == [HANDLE_COMMAND_TASK]
        assert jobs[0]["args"] == [str(tenant_id), "evolution", jid, "start"]


class TestCallbackRouting:
    """Button taps are a separate update type, and were previously dropped."""

    async def test_a_tap_is_queued(self, client, tenant_id) -> None:
        """``TelegramUpdate`` did not model ``callback_query`` at all, so a tap
        was parsed as an update with nothing in it and silently discarded."""
        response = await client.post(
            "/webhook/telegram", json=telegram_callback_update("m:1", 110)
        )
        assert response.status_code == 200

        jobs = await queued_jobs()
        assert [job["function"] for job in jobs] == [HANDLE_MENU_TAP_TASK]
        assert jobs[0]["args"] == [
            str(tenant_id),
            "telegram",
            TEST_PEER,
            "CALLBACK-1",
            "m:1",
        ]

    async def test_a_tap_is_never_buffered(self, client, tenant_id) -> None:
        """A tap carries no text. Buffering it would ask the model to answer
        nothing, which is exactly the empty turn the flush path now guards."""
        await client.post(
            "/webhook/telegram", json=telegram_callback_update("m:0", 111)
        )
        redis = await get_redis()
        assert await redis.llen(f"deb:msgs:{tenant_id}:{TEST_CHANNEL}:{TEST_PEER}") == 0

    async def test_a_callback_with_no_data_is_ignored(self, client, tenant_id) -> None:
        """Not every callback is one of our buttons."""
        payload = telegram_callback_update("m:0", 112)
        del payload["callback_query"]["data"]
        response = await client.post("/webhook/telegram", json=payload)

        assert response.status_code == 200
        assert await queued_jobs() == []

    async def test_an_unanswerable_callback_still_returns_200(
        self, client, tenant_id
    ) -> None:
        """No message means no chat to reply into, and the tap is dropped.

        The alternative — a 500 — would make Telegram retry a tap that can
        never be answered, and eventually disable the webhook over it.
        """
        response = await client.post(
            "/webhook/telegram",
            json={"update_id": 113, "callback_query": {"id": "ORPHAN"}},
        )
        assert response.status_code == 200
        assert await queued_jobs() == []
