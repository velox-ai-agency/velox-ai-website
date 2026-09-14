"""ARQ background tasks.

The webhook only buffers messages; everything expensive happens here so the HTTP
response never waits on I/O beyond a couple of Redis round-trips.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any
from uuid import UUID

from arq.connections import RedisSettings
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import async_session_factory
from app.core.logging import configure_logging
from app.models.message import Message
from app.models.tenant import Tenant
from app.services.bot_menu import load_bot_config, question_for
from app.services.channels import answer_callback_query, send_presence, send_reply
from app.services.commands import render_command
from app.services.conversations import get_or_create_conversation
from app.services.debounce import drain_buffer
from app.services.llm import LLMError
from app.services.replies import build_reply, persist_assistant_message
from app.services.transcription import transcribe

logger = logging.getLogger(__name__)

# Media the worker can turn into text. Telegram reports a voice note as "voice"
# and an uploaded audio file as "audio"; Evolution reports "voice". An image has
# no path here at all — see the no-content guard in ``flush_session``.
_TRANSCRIBABLE = frozenset({"voice", "audio"})


async def _keep_typing(
    channel: str, peer: str, stop: asyncio.Event, health: list[bool]
) -> None:
    """Re-send the typing signal until ``stop`` is set.

    Telegram expires the indicator after about five seconds, so sending it once
    would leave the customer watching nothing for the remaining half minute.

    Args:
        channel: Messaging channel.
        peer: Channel-side recipient.
        stop: Set when the reply is done and the signal should stop.
        health: Appended to with each attempt's outcome. A typing signal leaves
            no trace anywhere when it works and none when it fails, so without
            this a channel that never showed presence is indistinguishable from
            one that always did.
    """
    while not stop.is_set():
        try:
            health.append(await send_presence(channel, peer))
        except Exception:
            # Recorded as a failure rather than allowed to kill the loop: a task
            # that dies here is swallowed by the gather in ``flush_session``, so
            # the retries stop and nothing is reported — the same invisibility
            # this list exists to prevent.
            logger.debug(
                "reply.presence_error channel=%s peer=%s", channel, peer, exc_info=True
            )
            health.append(False)
        try:
            await asyncio.wait_for(stop.wait(), timeout=settings.typing_refresh_seconds)
        except TimeoutError:
            continue


async def _acknowledge_if_slow(channel: str, peer: str, stop: asyncio.Event) -> None:
    """Send one acknowledgement if the reply has not arrived in time.

    A typing indicator is invisible once the chat is closed, so this is the
    durable signal that the bot is alive and working. Deliberately not persisted
    as an assistant turn: it is delivery feedback rather than something the
    model said, and writing it into the history would feed it back as context on
    the next reply.
    """
    try:
        await asyncio.wait_for(stop.wait(), timeout=settings.acknowledge_after_seconds)
    except TimeoutError:
        sent = await send_reply(channel, peer, settings.acknowledge_text)
        logger.info(
            "reply.acknowledged channel=%s peer=%s sent=%s", channel, peer, sent
        )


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


async def _transcribe_voices(
    messages: list[dict[str, Any]], *, channel: str, peer: str
) -> dict[int, str]:
    """Transcribe every voice note in a burst, in parallel.

    Args:
        messages: The drained burst, in arrival order.
        channel: Messaging channel, for logging.
        peer: Channel-side user, for logging.

    Returns:
        Transcripts keyed by position in ``messages``. A note that failed to
        transcribe is absent rather than empty, so the caller can tell "this
        could not be read" apart from "the customer said nothing".
    """
    positions = [
        index
        for index, message in enumerate(messages)
        if message.get("media_type") in _TRANSCRIBABLE
    ]
    if not positions:
        return {}

    # In parallel: each note is two network round-trips, a burst can carry
    # several, and this is squarely on the path the customer is waiting on.
    outcomes = await asyncio.gather(
        *(transcribe(messages[index]) for index in positions),
        return_exceptions=True,
    )

    transcripts: dict[int, str] = {}
    for index, outcome in zip(positions, outcomes):
        if isinstance(outcome, BaseException):
            if not isinstance(outcome, Exception):
                # CancelledError: the worker is shutting down. Swallowing it
                # would keep a cancelled job alive.
                raise outcome
            # One unreadable note must not cost the customer the rest of the
            # burst, so this is logged and dropped rather than propagated.
            logger.warning(
                "flush.transcribe_failed channel=%s peer=%s message=%s error=%s",
                channel,
                peer,
                messages[index].get("message_id"),
                outcome,
            )
            continue
        transcripts[index] = outcome
    return transcripts


async def _combine_burst(
    messages: list[dict[str, Any]], *, channel: str, peer: str
) -> tuple[str, str | None]:
    """Flatten a burst into the single user turn the model will answer.

    Fragments are joined in arrival order so the model sees the customer's
    actual train of thought, not a set of disconnected lines — and a voice note
    takes its place in that order rather than being appended at the end.

    Args:
        messages: The drained burst, in arrival order.
        channel: Messaging channel, for logging.
        peer: Channel-side user, for logging.

    Returns:
        ``(text, media_type)``. Text is empty when the burst held nothing the
        model can answer. ``media_type`` is ``"voice"`` when any part of the
        turn was spoken, and is set even when the transcription failed — the
        turn still originated in a voice note, and the caller uses it to tell a
        failed transcription apart from media it has no path for at all.
    """
    transcripts = await _transcribe_voices(messages, channel=channel, peer=peer)

    parts: list[str] = []
    media_type: str | None = None
    for index, message in enumerate(messages):
        if message.get("media_type") in _TRANSCRIBABLE:
            media_type = "voice"
            spoken = transcripts.get(index)
            if spoken:
                parts.append(spoken)
            continue
        text = message.get("text") or ""
        if text:
            parts.append(text)

    return "\n".join(parts).strip(), media_type


@asynccontextmanager
async def _customer_feedback(channel: str, peer: str) -> AsyncIterator[None]:
    """Keep the customer informed for as long as the block takes.

    Wraps the wait between "message received" and "reply delivered" with a
    typing indicator and a slow-path acknowledgement, and stops both when the
    block exits. Extracted from ``flush_session`` because a menu tap goes
    through the same tens-of-seconds model chain and needs the same cover —
    and because the presence-failure warning below is too subtle to want a
    second copy of.

    Args:
        channel: Messaging channel.
        peer: Channel-side recipient.
    """
    stop = asyncio.Event()
    presence_health: list[bool] = []
    tasks = [
        asyncio.create_task(_keep_typing(channel, peer, stop, presence_health)),
        asyncio.create_task(_acknowledge_if_slow(channel, peer, stop)),
    ]
    try:
        yield
    finally:
        stop.set()
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        # Logged once per wait rather than per attempt: the useful signal is
        # "this channel never showed presence", and repeating it every four
        # seconds would bury the reply outcome it sits next to.
        if presence_health and not any(presence_health):
            logger.warning(
                "reply.presence_failed channel=%s peer=%s attempts=%d",
                channel,
                peer,
                len(presence_health),
            )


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

    tenant_uuid = UUID(tenant_id)

    # Customer feedback starts here rather than after the user turn is
    # persisted, because fetching and transcribing a voice note is seconds of
    # work — silence the customer would otherwise spend watching nothing. It
    # also makes the acknowledgement timer measure what the customer actually
    # experiences, from "message received" to "reply delivered", instead of only
    # the model call at the far end of it. Without it the customer's 30-60s wait
    # becomes 35-65s with no additional signal.
    async with _customer_feedback(channel, peer):
        combined, media_type = await _combine_burst(messages, channel=channel, peer=peer)

        # Nothing here the model could answer. A voice note that failed to
        # transcribe and an image both land in this branch. Persisting the empty
        # turn instead — which is what happened before — asks the model to reply
        # to nothing and spends the whole chain doing it, while the customer
        # waits for an answer to a question nobody asked.
        if not combined:
            # "voice" means the burst did carry speech and it could not be read;
            # None means it carried only something with no text path. Telling
            # someone who sent a picture that their voice note was inaudible
            # would be a lie about what happened.
            await send_reply(
                channel,
                peer,
                settings.voice_failed_text
                if media_type == "voice"
                else settings.unsupported_media_text,
            )
            logger.info(
                "flush.no_content tenant=%s channel=%s peer=%s bundled=%d media=%s",
                tenant_id,
                channel,
                peer,
                len(messages),
                media_type,
            )
            return {"status": "no_content", "bundled": len(messages)}

        async with async_session_factory() as session:
            conversation = await get_or_create_conversation(
                session, tenant_uuid, channel, peer
            )
            session.add(
                Message(
                    tenant_id=tenant_uuid,
                    conversation_id=conversation.id,
                    role="user",
                    content=combined,
                    media_type=media_type,
                )
            )
            await session.commit()
            conversation_id = conversation.id

        logger.info(
            "flush.persisted tenant=%s channel=%s peer=%s bundled=%d media=%s "
            "conversation=%s",
            tenant_id,
            channel,
            peer,
            len(messages),
            media_type,
            conversation_id,
        )

        # The model call is the slow part, so it runs against a fresh session
        # rather than holding one open across a multi-second network round-trip.
        async with async_session_factory() as session:
            outcome = await _reply_and_deliver(
                session, tenant_uuid, conversation_id, channel, peer
            )

    # The acknowledgement has already promised a reply, so failing silently now
    # is worse than never having spoken. Say something instead.
    if outcome.get("reply") in ("llm_failed", "error"):
        await send_reply(channel, peer, settings.failure_text)
        logger.info("reply.failure_notice_sent channel=%s peer=%s", channel, peer)

    return {
        "status": "ok",
        "bundled": len(messages),
        "conversation_id": str(conversation_id),
        "characters": len(combined),
        **outcome,
    }


async def handle_command(
    ctx: dict[str, Any],
    tenant_id: str,
    channel: str,
    peer: str,
    command: str,
) -> dict[str, Any]:
    """Answer a bot command with the tenant's greeting and services menu.

    Persists nothing. A greeting is not a conversation turn, and writing it
    into the history would feed the same welcome back to the model as context
    on every reply that follows.

    Args:
        ctx: ARQ worker context.
        tenant_id: Owning tenant, as a string UUID.
        channel: Messaging channel.
        peer: Channel-side user identifier.
        command: Lowercased command name, already known to be one we answer.

    Returns:
        A summary dict; ``send_failed`` when the channel rejected the message.
    """
    async with async_session_factory() as session:
        tenant = await session.get(Tenant, UUID(tenant_id))
        if tenant is None:
            logger.warning(
                "command.unknown_tenant tenant=%s command=%s", tenant_id, command
            )
            return {"status": "no_tenant", "command": command}
        config = load_bot_config(tenant)

    text, keyboard = render_command(config, command, channel=channel)
    sent = await send_reply(channel, peer, text, reply_markup=keyboard)
    logger.info(
        "command.sent tenant=%s channel=%s peer=%s command=%s menu_items=%d sent=%s",
        tenant_id,
        channel,
        peer,
        command,
        len(config.menu),
        sent,
    )
    return {
        "status": "sent" if sent else "send_failed",
        "command": command,
        "menu_items": len(config.menu),
    }


async def handle_menu_tap(
    ctx: dict[str, Any],
    tenant_id: str,
    channel: str,
    peer: str,
    callback_id: str,
    data: str,
) -> dict[str, Any]:
    """Answer a tapped menu button through the normal reply path.

    The tap is answered by the bot's real brain, not a canned string. The menu
    is a shortcut into the same knowledge base, so an answer given here cannot
    drift from what the bot would say if the customer had typed the question —
    at the cost of the full RAG and model chain, which is what the typing
    indicator and the acknowledgement exist to cover.

    The resolved question is persisted as a real user turn: as far as the
    conversation is concerned the customer did ask it, and leaving it out would
    give the model an answer with no question in front of it.

    Args:
        ctx: ARQ worker context.
        tenant_id: Owning tenant, as a string UUID.
        channel: Messaging channel.
        peer: Channel-side user identifier.
        callback_id: Telegram's id for this callback.
        data: The raw ``callback_data`` string from the button.

    Returns:
        A summary dict. ``stale`` when the menu changed under the tap.
    """
    # Answered before anything else: Telegram spins the button until this
    # lands, and the model chain behind the reply takes tens of seconds.
    await answer_callback_query(callback_id)

    tenant_uuid = UUID(tenant_id)
    async with async_session_factory() as session:
        tenant = await session.get(Tenant, tenant_uuid)
        if tenant is None:
            logger.warning("menu.unknown_tenant tenant=%s data=%s", tenant_id, data)
            return {"status": "no_tenant"}
        config = load_bot_config(tenant)

    question = question_for(config.menu, data)
    if question is None:
        # The button no longer points at anything. Asking the question now at
        # that position would answer something the customer never chose.
        await send_reply(channel, peer, settings.menu_expired_text)
        logger.info(
            "menu.stale tenant=%s channel=%s peer=%s data=%s", tenant_id, channel, peer, data
        )
        return {"status": "stale"}

    async with _customer_feedback(channel, peer):
        async with async_session_factory() as session:
            conversation = await get_or_create_conversation(
                session, tenant_uuid, channel, peer
            )
            session.add(
                Message(
                    tenant_id=tenant_uuid,
                    conversation_id=conversation.id,
                    role="user",
                    content=question,
                )
            )
            await session.commit()
            conversation_id = conversation.id

        async with async_session_factory() as session:
            outcome = await _reply_and_deliver(
                session, tenant_uuid, conversation_id, channel, peer
            )

    if outcome.get("reply") in ("llm_failed", "error"):
        await send_reply(channel, peer, settings.failure_text)
        logger.info("menu.failure_notice_sent channel=%s peer=%s", channel, peer)

    return {
        "status": "ok",
        "conversation_id": str(conversation_id),
        "question": question,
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

    functions = [flush_session, handle_command, handle_menu_tap]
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


__all__ = ["WorkerSettings", "flush_session", "handle_command", "handle_menu_tap"]
