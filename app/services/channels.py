"""Outbound delivery to messaging channels.

Sending is best-effort by design: a reply that reached the database but not the
customer is a delivery problem, not a pipeline failure. Nothing here raises, so
a dead channel cannot make an ARQ job fail — and since the debounce buffer was
already drained, a retry could not reproduce the reply anyway.
"""

import logging

import httpx

from app.core.config import settings

logger = logging.getLogger(__name__)

# Telegram hard-caps a message at 4096 characters; WhatsApp is far larger, but
# chunking there too keeps one reply from arriving as an unscannable wall.
TELEGRAM_MAX_CHARS = 4096
WHATSAPP_MAX_CHARS = 4096


def _chunk(text: str, limit: int) -> list[str]:
    """Split text into pieces no longer than ``limit``, preferring word breaks.

    Args:
        text: Text to split.
        limit: Maximum characters per piece.

    Returns:
        One or more non-empty pieces.
    """
    if len(text) <= limit:
        return [text] if text else []

    chunks: list[str] = []
    remaining = text
    while len(remaining) > limit:
        split_at = remaining.rfind("\n", 0, limit)
        if split_at <= 0:
            split_at = remaining.rfind(" ", 0, limit)
        if split_at <= 0:
            split_at = limit
        chunks.append(remaining[:split_at].rstrip())
        remaining = remaining[split_at:].lstrip()
    if remaining:
        chunks.append(remaining)
    return [chunk for chunk in chunks if chunk]


def _normalize_peer(channel: str, peer: str) -> str:
    """Convert a stored peer identifier into what the channel API expects."""
    if channel == "telegram":
        return peer
    # Evolution receives JIDs like 201234@s.whatsapp.net but sends to bare numbers.
    return peer.split("@", 1)[0]


async def send_reply(
    channel: str,
    peer: str,
    text: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> bool:
    """Deliver a reply over the given channel.

    Args:
        channel: ``telegram`` or ``evolution``.
        peer: Stored peer identifier from the conversation.
        text: Reply body.
        client: Injected HTTP client (used by tests); one is created if omitted.

    Returns:
        True if every chunk was accepted by the channel, False otherwise.
    """
    if not text.strip():
        return False

    if channel == "telegram":
        return await _send_telegram(peer, text, client=client)
    if channel in ("evolution", "whatsapp"):
        return await _send_evolution(peer, text, client=client)

    logger.warning("channel.unsupported channel=%s peer=%s", channel, peer)
    return False


async def _send_telegram(
    peer: str, text: str, *, client: httpx.AsyncClient | None = None
) -> bool:
    """Send one or more messages via the Telegram Bot API."""
    if not settings.telegram_bot_token:
        logger.warning("channel.telegram_no_token peer=%s", peer)
        return False

    try:
        chat_id: int | str = int(peer)
    except ValueError:
        chat_id = peer

    url = f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendMessage"
    owns_client = client is None
    http_client = client or httpx.AsyncClient(timeout=settings.llm_timeout_seconds)
    delivered = True

    try:
        for chunk in _chunk(text, TELEGRAM_MAX_CHARS):
            try:
                response = await http_client.post(
                    url, json={"chat_id": chat_id, "text": chunk}
                )
            except httpx.HTTPError as exc:
                logger.error("channel.telegram_transport_error peer=%s error=%s", peer, exc)
                return False
            if response.status_code >= 400:
                logger.error(
                    "channel.telegram_error peer=%s status=%s body=%s",
                    peer,
                    response.status_code,
                    response.text[:200],
                )
                delivered = False
    finally:
        if owns_client:
            await http_client.aclose()

    if delivered:
        logger.info("channel.telegram_sent peer=%s chars=%d", peer, len(text))
    return delivered


async def _send_evolution(
    peer: str, text: str, *, client: httpx.AsyncClient | None = None
) -> bool:
    """Send one or more messages via Evolution API (WhatsApp)."""
    if not settings.evolution_api_key:
        logger.warning("channel.evolution_no_key peer=%s", peer)
        return False

    number = _normalize_peer("evolution", peer)
    url = (
        f"{settings.evolution_api_url.rstrip('/')}"
        f"/message/sendText/{settings.evolution_instance_name}"
    )
    owns_client = client is None
    http_client = client or httpx.AsyncClient(timeout=settings.llm_timeout_seconds)
    delivered = True

    try:
        for chunk in _chunk(text, WHATSAPP_MAX_CHARS):
            try:
                response = await http_client.post(
                    url,
                    headers={"apikey": settings.evolution_api_key},
                    json={"number": number, "text": chunk},
                )
            except httpx.HTTPError as exc:
                logger.error("channel.evolution_transport_error peer=%s error=%s", peer, exc)
                return False
            if response.status_code >= 400:
                logger.error(
                    "channel.evolution_error peer=%s status=%s body=%s",
                    peer,
                    response.status_code,
                    response.text[:200],
                )
                delivered = False
    finally:
        if owns_client:
            await http_client.aclose()

    if delivered:
        logger.info("channel.evolution_sent peer=%s chars=%d", peer, len(text))
    return delivered
