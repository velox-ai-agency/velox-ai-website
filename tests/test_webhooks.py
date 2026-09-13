"""Webhook contract tests.

The rule these defend: a webhook always answers HTTP 200. Platforms retry
non-200s and disable endpoints that keep failing, so a crash here costs the
tenant its channel — not just one message.
"""

import pytest

import app.services.debounce as debounce_module
from app.core.redis import get_redis
from tests.conftest import (
    TEST_CHANNEL,
    TEST_PEER,
    evolution_message,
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
