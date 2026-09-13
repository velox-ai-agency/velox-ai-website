"""Message debouncing.

Users on WhatsApp/Telegram send fragmented thoughts ("hi", "are you there?",
"I need a quote for..."). Replying to each fragment produces several AI replies
to what was really one message. This module buffers a user's messages in Redis
for a short window and schedules a single flush job once the burst settles.

Flow:
    1. ``buffer_message`` appends the payload to a per-user Redis list.
    2. The first message of a burst wins an ``NX`` lock and defers an ARQ
       ``flush_session`` job by ``settings.debounce_seconds``.
    3. The worker calls ``drain_buffer``, which atomically reads and clears the
       list plus the lock, so a message arriving mid-flush starts a new burst.

Keys:
    ``deb:msgs:{tenant_id}:{channel}:{peer}`` — buffered payloads (Redis list)
    ``deb:lock:{tenant_id}:{channel}:{peer}`` — burst marker (short TTL)
"""

import json
import logging
from typing import Any

from app.core.arq import get_arq_pool
from app.core.config import settings
from app.core.redis import get_redis

logger = logging.getLogger(__name__)

FLUSH_TASK_NAME = "flush_session"


def _buffer_key(tenant_id: str, channel: str, peer: str) -> str:
    """Build the Redis key holding a user's buffered messages."""
    return f"deb:msgs:{tenant_id}:{channel}:{peer}"


def _lock_key(tenant_id: str, channel: str, peer: str) -> str:
    """Build the Redis key marking an in-flight burst for a user."""
    return f"deb:lock:{tenant_id}:{channel}:{peer}"


async def buffer_message(
    tenant_id: str,
    channel: str,
    peer: str,
    payload: dict[str, Any],
) -> bool:
    """Append a message to the user's buffer and schedule a flush if it's the first.

    Args:
        tenant_id: Owning tenant, as a string UUID.
        channel: Messaging channel — ``telegram``, ``whatsapp``, or ``evolution``.
        peer: Channel-specific user identifier (chat id, phone, or remoteJid).
        payload: The normalized inbound message to persist at flush time.

    Returns:
        True if this message started a new burst (and scheduled the flush job),
        False if it joined an existing burst.

    Raises:
        Exception: Propagates Redis/ARQ errors so the caller can decide how to
            degrade. Webhooks must still answer 200 — see ``app.api.webhooks``.
    """
    redis = await get_redis()
    buffer_key = _buffer_key(tenant_id, channel, peer)
    lock_key = _lock_key(tenant_id, channel, peer)

    async with redis.pipeline(transaction=True) as pipe:
        pipe.rpush(buffer_key, json.dumps(payload, ensure_ascii=False))
        pipe.expire(buffer_key, settings.buffer_ttl_seconds)
        await pipe.execute()

    # Only the first message of a burst owns the lock, so exactly one flush is
    # scheduled no matter how many fragments arrive in the window.
    is_first = await redis.set(
        lock_key,
        "1",
        nx=True,
        ex=int(settings.debounce_seconds) + 5,
    )
    if not is_first:
        return False

    pool = await get_arq_pool()
    await pool.enqueue_job(
        FLUSH_TASK_NAME,
        tenant_id,
        channel,
        peer,
        _defer_by=settings.debounce_seconds,
    )
    logger.info(
        "debounce.scheduled tenant=%s channel=%s peer=%s delay=%.1fs",
        tenant_id,
        channel,
        peer,
        settings.debounce_seconds,
    )
    return True


async def drain_buffer(tenant_id: str, channel: str, peer: str) -> list[dict[str, Any]]:
    """Atomically read and clear a user's buffered messages.

    Reading, clearing the list, and clearing the lock happen in one transaction,
    so a message arriving mid-flush cannot be lost or double-processed: it lands
    after the clear and schedules its own burst.

    Args:
        tenant_id: Owning tenant, as a string UUID.
        channel: Messaging channel.
        peer: Channel-specific user identifier.

    Returns:
        Buffered payloads oldest-first. Empty if another worker already drained them.
    """
    redis = await get_redis()
    buffer_key = _buffer_key(tenant_id, channel, peer)
    lock_key = _lock_key(tenant_id, channel, peer)

    async with redis.pipeline(transaction=True) as pipe:
        pipe.lrange(buffer_key, 0, -1)
        pipe.delete(buffer_key)
        pipe.delete(lock_key)
        raw_items, _, _ = await pipe.execute()

    messages: list[dict[str, Any]] = []
    for raw in raw_items:
        try:
            messages.append(json.loads(raw))
        except json.JSONDecodeError:
            logger.warning("debounce.corrupt_payload tenant=%s peer=%s", tenant_id, peer)
    return messages
