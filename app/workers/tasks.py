"""ARQ background tasks.

The webhook only buffers messages; everything expensive happens here so the HTTP
response never waits on I/O beyond a couple of Redis round-trips.
"""

import logging
from typing import Any
from uuid import UUID

from arq.connections import RedisSettings
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import async_session_factory
from app.core.logging import configure_logging
from app.models.message import Message
from app.services.channels import send_reply
from app.services.conversations import get_or_create_conversation
from app.services.debounce import drain_buffer
from app.services.llm import LLMError
from app.services.replies import build_reply, persist_assistant_message

logger = logging.getLogger(__name__)


async def _reply_and_deliver(
    session: AsyncSession,
    tenant_id: UUID,
    conversation_id: UUID,
    channel: str,
    peer: str,
) -> dict[str, Any]:
    """Generate, store, and send the reply for a flushed burst.

    This never raises. The burst is already committed to the database and its
    Redis buffer is already drained, so failing the job would only produce a
    retry that finds nothing to do — the customer would still have no reply.
    Logging the failure and returning a status keeps that visible without
    pretending a retry would help.

    Args:
        session: Open database session.
        tenant_id: Owning tenant.
        conversation_id: Conversation being replied to.
        channel: Messaging channel to deliver on.
        peer: Channel-side recipient.

    Returns:
        A dict describing the reply outcome.
    """
    try:
        result = await build_reply(session, tenant_id, conversation_id)
        await persist_assistant_message(session, tenant_id, conversation_id, result)
    except LLMError as exc:
        logger.error(
            "reply.llm_failed tenant=%s conversation=%s error=%s", tenant_id, conversation_id, exc
        )
        return {"reply": "llm_failed", "detail": str(exc)[:500]}
    # Broad on purpose: see the docstring — a reply-path bug must not fail a flush.
    except Exception:
        logger.exception("reply.failed tenant=%s conversation=%s", tenant_id, conversation_id)
        return {"reply": "error"}

    delivered = await send_reply(channel, peer, result.text)
    if not delivered:
        logger.warning(
            "reply.undelivered tenant=%s conversation=%s channel=%s peer=%s",
            tenant_id,
            conversation_id,
            channel,
            peer,
        )
    return {"reply": "sent" if delivered else "send_failed", "model": result.model}


async def flush_session(
    ctx: dict[str, Any],
    tenant_id: str,
    channel: str,
    peer: str,
) -> dict[str, Any]:
    """Persist a user's debounced message burst as one bundled message, then reply.

    Args:
        ctx: ARQ worker context (holds the shared Redis pool).
        tenant_id: Owning tenant, as a string UUID.
        channel: Messaging channel.
        peer: Channel-side user identifier.

    Returns:
        A summary dict recording what was flushed and how the reply went.
    """
    messages = await drain_buffer(tenant_id, channel, peer)
    if not messages:
        logger.info("flush.empty tenant=%s channel=%s peer=%s", tenant_id, channel, peer)
        return {"status": "empty", "bundled": 0}

    # Fragments are joined in arrival order so the model sees the user's actual
    # train of thought, not a set of disconnected lines.
    combined = "\n".join(m.get("text", "") for m in messages if m.get("text")).strip()
    tenant_uuid = UUID(tenant_id)

    async with async_session_factory() as session:
        conversation = await get_or_create_conversation(session, tenant_uuid, channel, peer)
        session.add(
            Message(
                tenant_id=tenant_uuid,
                conversation_id=conversation.id,
                role="user",
                content=combined,
            )
        )
        await session.commit()
        conversation_id = conversation.id

    logger.info(
        "flush.persisted tenant=%s channel=%s peer=%s bundled=%d conversation=%s",
        tenant_id,
        channel,
        peer,
        len(messages),
        conversation_id,
    )

    # The model call is the slow part, so it runs against a fresh session rather
    # than holding one open across a multi-second network round-trip.
    async with async_session_factory() as session:
        outcome = await _reply_and_deliver(
            session, tenant_uuid, conversation_id, channel, peer
        )

    return {
        "status": "ok",
        "bundled": len(messages),
        "conversation_id": str(conversation_id),
        "characters": len(combined),
        **outcome,
    }


async def _on_startup(ctx: dict[str, Any]) -> None:
    """Configure logging, then log worker readiness.

    The worker is a separate process from the API and does not inherit the
    API's logging setup. Without this it runs at Python's default WARNING
    level, so every INFO line is discarded — including ``flush.persisted`` and
    the channel send results in ``_send_telegram``. That made a successfully
    delivered reply and a dropped one look identical in the logs, which is
    exactly the wrong way round for the question "is the bot replying?".
    """
    configure_logging(settings.log_level, json_output=settings.log_format == "json")
    logger.info("worker.started queue=%s", ctx.get("redis") and "connected")


async def _on_shutdown(ctx: dict[str, Any]) -> None:
    """Log worker shutdown."""
    logger.info("worker.stopped")


class WorkerSettings:
    """ARQ worker configuration.

    Run with::

        .venv/bin/arq app.workers.tasks.WorkerSettings
    """

    functions = [flush_session]
    on_startup = _on_startup
    on_shutdown = _on_shutdown
    redis_settings = RedisSettings.from_dsn(settings.redis_url)
    queue_name = settings.arq_queue_name
    max_tries = 3
    # Worst case is one timeout per model in the fallback chain, plus the
    # database writes around it. Capped so a long chain cannot produce a job
    # timeout longer than the queue is willing to hold.
    job_timeout = min(int(settings.llm_timeout_seconds * len(settings.llm_models)) + 30, 900)
    keep_result = 3600


__all__ = ["WorkerSettings", "flush_session"]
