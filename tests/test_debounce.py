"""Debounce pipeline tests — the behaviour the 2.5s window exists for."""

import asyncio

import pytest
from sqlalchemy import func, select

from app.core.database import async_session_factory
from app.core.redis import get_redis
from app.models.conversation import Conversation
from app.models.message import Message
from tests.conftest import TEST_CHANNEL, TEST_PEER, run_worker_once, telegram_update

DEBOUNCE_WAIT = 3.0


class TestBuffering:
    """What happens between the webhook and the worker."""

    async def test_first_message_takes_the_burst_lock(self, client, tenant_id) -> None:
        """Exactly one message per burst schedules the flush job."""
        await client.post("/webhook/telegram", json=telegram_update("first", 10))

        redis = await get_redis()
        assert await redis.exists(f"deb:lock:{tenant_id}:{TEST_CHANNEL}:{TEST_PEER}") == 1

    async def test_followup_messages_join_the_burst(self, client, tenant_id) -> None:
        """Later fragments append to the same buffer rather than starting a job."""
        for i in range(3):
            await client.post("/webhook/telegram", json=telegram_update(f"part {i}", 20 + i))

        redis = await get_redis()
        assert await redis.llen(f"deb:msgs:{tenant_id}:{TEST_CHANNEL}:{TEST_PEER}") == 3


class TestFlushing:
    """What the worker does once the window closes."""

    async def test_burst_becomes_one_bundled_message(self, client, tenant_id) -> None:
        """Three fragments persist as a single message, in arrival order."""
        fragments = ["مرحبا", "عندكم عرض؟", "وممكن الأسعار"]
        for i, text in enumerate(fragments):
            await client.post("/webhook/telegram", json=telegram_update(text, 30 + i))

        await asyncio.sleep(DEBOUNCE_WAIT)
        await run_worker_once()

        async with async_session_factory() as session:
            messages = (
                (
                    await session.execute(
                        select(Message)
                        .where(Message.tenant_id == tenant_id, Message.role == "user")
                        .order_by(Message.created_at)
                    )
                )
                .scalars()
                .all()
            )

        assert len(messages) == 1
        assert messages[0].content.split("\n") == fragments

    async def test_buffer_is_drained_after_flush(self, client, tenant_id) -> None:
        """A flushed burst leaves no residue that a later job could replay."""
        await client.post("/webhook/telegram", json=telegram_update("hello", 40))

        await asyncio.sleep(DEBOUNCE_WAIT)
        await run_worker_once()

        redis = await get_redis()
        assert await redis.llen(f"deb:msgs:{tenant_id}:{TEST_CHANNEL}:{TEST_PEER}") == 0

    async def test_second_burst_creates_a_second_message(self, client, tenant_id) -> None:
        """Releasing the lock lets a later burst start its own flush."""
        await client.post("/webhook/telegram", json=telegram_update("burst one", 50))
        await asyncio.sleep(DEBOUNCE_WAIT)
        await run_worker_once()

        await client.post("/webhook/telegram", json=telegram_update("burst two", 51))
        await asyncio.sleep(DEBOUNCE_WAIT)
        await run_worker_once()

        async with async_session_factory() as session:
            message_count = (
                await session.execute(
                    select(func.count())
                    .select_from(Message)
                    .where(Message.tenant_id == tenant_id, Message.role == "user")
                )
            ).scalar_one()
            conversation_count = (
                await session.execute(
                    select(func.count())
                    .select_from(Conversation)
                    .where(Conversation.tenant_id == tenant_id)
                )
            ).scalar_one()

        assert message_count == 2
        assert conversation_count == 1, "both bursts belong to the same conversation"

    async def test_worker_flush_is_idempotent_on_empty_buffer(self, tenant_id) -> None:
        """A job whose buffer was already drained is a no-op, not an error."""
        from app.workers.tasks import flush_session

        result = await flush_session({}, str(tenant_id), TEST_CHANNEL, TEST_PEER)
        assert result["status"] == "empty"
