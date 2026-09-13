"""Inbound webhook endpoints.

Contract: respond HTTP 200 fast, always. Every platform here retries failed
deliveries and eventually disables a webhook that keeps erroring, so a malformed
payload or a Redis outage must never turn into a non-200. Work is buffered and
handed to an ARQ worker; nothing here calls an LLM or the database in the
request path except a cached tenant lookup.
"""

import logging
import secrets
from typing import Any

from fastapi import APIRouter, Request, Response

from app.core.database import async_session_factory
from app.core.config import settings
from app.schemas.webhook import (
    EvolutionWebhook,
    InboundMessage,
    TelegramUpdate,
)
from app.services.debounce import buffer_message
from app.services.tenants import resolve_tenant_id

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/webhook", tags=["webhooks"])


def _secret_ok(provided: str | None, expected: str) -> bool:
    """Check a webhook secret without leaking it through comparison timing.

    Args:
        provided: The header value, or None when the header is absent.
        expected: The configured secret.

    Returns:
        True when the two match.
    """
    # Compared as bytes rather than str: compare_digest rejects non-ASCII str,
    # so a secret containing an Arabic character or an emoji would raise here —
    # inside the route's deliberately broad except, where it would drop every
    # message and report only "webhook failed". Encoding first removes the
    # failure mode instead of documenting it.
    return provided is not None and secrets.compare_digest(
        provided.encode("utf-8"), expected.encode("utf-8")
    )


def _extract_telegram_text(update: TelegramUpdate) -> InboundMessage | None:
    """Normalize a Telegram update into an InboundMessage.

    Args:
        update: Parsed Telegram update.

    Returns:
        The normalized message, or None if the update carries nothing actionable.
    """
    message = update.message or update.edited_message
    if message is None:
        return None

    media_type = None
    text = message.text or message.caption or ""
    if message.voice is not None:
        media_type = "voice"
    elif message.audio is not None:
        media_type = "audio"

    # Voice notes carry no text until Phase 4 transcribes them; buffering them
    # now means transcription can be added without changing this path.
    if not text and media_type is None:
        return None

    sender = message.from_
    return InboundMessage(
        channel="telegram",
        peer=str(message.chat.id),
        text=text,
        sender_name=(sender.first_name if sender else None),
        message_id=str(message.message_id),
        media_type=media_type,
        raw=message.model_dump(by_alias=True, exclude_none=True),
    )


def _extract_evolution_text(payload: EvolutionWebhook) -> InboundMessage | None:
    """Normalize an Evolution API event into an InboundMessage.

    Args:
        payload: Parsed Evolution webhook payload.

    Returns:
        The normalized message, or None if the event isn't an inbound user message.
    """
    if payload.event not in (None, "messages.upsert"):
        return None
    if payload.data is None:
        return None

    # Never react to the account's own outgoing messages.
    if payload.data.key.fromMe:
        return None

    content = payload.data.message
    text = ""
    media_type = None
    if content is not None:
        if content.conversation:
            text = content.conversation
        elif content.extendedTextMessage:
            text = content.extendedTextMessage.get("text", "") or ""
        elif content.audioMessage:
            media_type = "voice"
        elif content.imageMessage:
            media_type = "image"

    if not text and media_type is None:
        return None

    return InboundMessage(
        channel="evolution",
        peer=payload.data.key.remoteJid,
        text=text,
        sender_name=payload.data.pushName,
        message_id=payload.data.key.id,
        media_type=media_type,
        raw=payload.model_dump(by_alias=True, exclude_none=True),
    )


async def _ingest(message: InboundMessage, identifier: str | None) -> None:
    """Resolve the tenant and buffer the message for debounced processing.

    Args:
        message: Normalized inbound message.
        identifier: Channel-side identity used to resolve the tenant.
    """
    async with async_session_factory() as session:
        tenant_id = await resolve_tenant_id(session, message.channel, identifier)

    if tenant_id is None:
        logger.warning(
            "webhook.no_tenant channel=%s peer=%s — is the database seeded?",
            message.channel,
            message.peer,
        )
        return

    await buffer_message(
        str(tenant_id),
        message.channel,
        message.peer,
        message.model_dump(exclude_none=True),
    )


@router.post("/telegram")
async def telegram_webhook(request: Request) -> Response:
    """Receive Telegram updates.

    Returns:
        Always HTTP 200 — see the module docstring.
    """
    try:
        if settings.telegram_webhook_secret and not _secret_ok(
            request.headers.get("X-Telegram-Bot-Api-Secret-Token"),
            settings.telegram_webhook_secret,
        ):
            logger.warning("webhook.telegram.bad_secret")
            return Response(status_code=200)

        raw: dict[str, Any] = await request.json()
        update = TelegramUpdate.model_validate(raw)
        message = _extract_telegram_text(update)
        if message is not None:
            await _ingest(message, identifier=None)
    except Exception:
        # Deliberately broad: a 500 here would make Telegram retry and,
        # eventually, disable the webhook entirely.
        logger.exception("webhook.telegram.failed")

    return Response(status_code=200)


@router.post("/evolution")
async def evolution_webhook(request: Request) -> Response:
    """Receive Evolution API (WhatsApp) events.

    Returns:
        Always HTTP 200 — see the module docstring.
    """
    try:
        # Evolution has no webhook authentication of its own — the secret is a
        # custom header we ask it to send. Without it the endpoint is open, and
        # a forged messages.upsert arrives looking exactly like a customer's.
        if settings.evolution_webhook_secret and not _secret_ok(
            request.headers.get("X-Webhook-Secret"),
            settings.evolution_webhook_secret,
        ):
            logger.warning("webhook.evolution.bad_secret")
            return Response(status_code=200)

        raw: dict[str, Any] = await request.json()
        payload = EvolutionWebhook.model_validate(raw)
        message = _extract_evolution_text(payload)
        if message is not None:
            await _ingest(message, identifier=payload.instance)
    except Exception:
        logger.exception("webhook.evolution.failed")

    return Response(status_code=200)
