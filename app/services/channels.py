"""Outbound delivery to messaging channels.

Sending is best-effort by design: a reply that reached the database but not the
customer is a delivery problem, not a pipeline failure. Nothing here raises, so
a dead channel cannot make an ARQ job fail — and since the debounce buffer was
already drained, a retry could not reproduce the reply anyway.
"""

import logging
from typing import Any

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
    reply_markup: dict | None = None,
    client: httpx.AsyncClient | None = None,
) -> bool:
    """Deliver a reply over the given channel.

    Args:
        channel: ``telegram`` or ``evolution``.
        peer: Stored peer identifier from the conversation.
        text: Reply body.
        reply_markup: Channel-native keyboard to attach, if the channel has
            one. Ignored by channels that do not — Evolution renders the menu
            as text instead (see ``app.services.bot_menu``).
        client: Injected HTTP client (used by tests); one is created if omitted.

    Returns:
        True if every chunk was accepted by the channel, False otherwise.
    """
    if not text.strip():
        return False

    if channel == "telegram":
        return await _send_telegram(
            peer, text, reply_markup=reply_markup, client=client
        )
    if channel in ("evolution", "whatsapp"):
        return await _send_evolution(peer, text, client=client)

    logger.warning("channel.unsupported channel=%s peer=%s", channel, peer)
    return False


async def answer_callback_query(
    callback_id: str,
    *,
    text: str | None = None,
    client: httpx.AsyncClient | None = None,
) -> bool:
    """Acknowledge a Telegram button tap, clearing the client's spinner.

    Telegram shows a loading indicator on the button until this is called, so
    skipping it makes every tap look like it did nothing for the seconds before
    the answer arrives. Best-effort like the rest of this module.

    Note:
        This is Telegram-only. Evolution has no callback concept, so a tap
        there cannot exist to acknowledge.

    Args:
        callback_id: The callback query's id.
        text: Optional notice shown briefly to the user. Kept unused by default
            because the answer itself is what the customer is waiting for.
        client: Injected HTTP client (used by tests); one is created if omitted.

    Returns:
        True if Telegram accepted the acknowledgement.
    """
    if not settings.telegram_bot_token:
        return False

    payload: dict[str, Any] = {"callback_query_id": callback_id}
    if text:
        payload["text"] = text
    return await _post_best_effort(
        f"https://api.telegram.org/bot{settings.telegram_bot_token}"
        "/answerCallbackQuery",
        payload,
        callback_id,
        label="telegram_callback",
        client=client,
    )


async def send_presence(
    channel: str,
    peer: str,
    *,
    client: httpx.AsyncClient | None = None,
) -> bool:
    """Show a typing indicator on the channel, if it has one.

    Best-effort like the rest of this module: a channel that cannot show presence
    is not an error and nothing here raises. Telegram expires the signal after
    roughly five seconds, so a caller that needs it to stay visible must re-send
    it — see ``_keep_typing`` in ``app.workers.tasks``.

    Args:
        channel: ``telegram`` or ``evolution``.
        peer: Stored peer identifier from the conversation.
        client: Injected HTTP client (used by tests); one is created if omitted.

    Returns:
        True if the channel accepted the signal.
    """
    if channel == "telegram":
        return await _presence_telegram(peer, client=client)
    if channel in ("evolution", "whatsapp"):
        return await _presence_evolution(peer, client=client)
    return False


async def _post_best_effort(
    url: str,
    payload: dict,
    peer: str,
    *,
    label: str,
    headers: dict[str, str] | None = None,
    client: httpx.AsyncClient | None = None,
) -> bool:
    """POST a side-channel signal, swallowing every failure.

    A typing indicator and a callback acknowledgement are both courtesies: the
    reply that follows is the product, and a channel outage while sending one
    must never affect it. Failures are logged at debug because they are
    expected whenever the channel is not configured for the peer.
    """
    owns_client = client is None
    http_client = client or httpx.AsyncClient(timeout=settings.llm_timeout_seconds)
    try:
        response = await http_client.post(url, json=payload, headers=headers)
    except httpx.HTTPError as exc:
        logger.debug("channel.%s_transport_error peer=%s error=%s", label, peer, exc)
        return False
    finally:
        if owns_client:
            await http_client.aclose()
    if response.status_code >= 400:
        logger.debug(
            "channel.%s_error peer=%s status=%s", label, peer, response.status_code
        )
        return False
    return True


async def _presence_telegram(
    peer: str, *, client: httpx.AsyncClient | None = None
) -> bool:
    """Send Telegram's ``typing`` chat action, which posts no message."""
    if not settings.telegram_bot_token:
        return False
    try:
        chat_id: int | str = int(peer)
    except ValueError:
        chat_id = peer
    return await _post_best_effort(
        f"https://api.telegram.org/bot{settings.telegram_bot_token}/sendChatAction",
        {"chat_id": chat_id, "action": "typing"},
        peer,
        label="telegram_presence",
        client=client,
    )


async def _presence_evolution(
    peer: str, *, client: httpx.AsyncClient | None = None
) -> bool:
    """Mark the WhatsApp chat as composing.

    ``delay`` is required by this Evolution version: it is how long the presence
    should be shown for, so it tracks the refresh interval.
    """
    if not settings.evolution_api_key:
        return False
    return await _post_best_effort(
        f"{settings.evolution_api_url.rstrip('/')}"
        f"/chat/sendPresence/{settings.evolution_instance_name}",
        {
            "number": _normalize_peer("evolution", peer),
            "presence": "composing",
            "delay": int(settings.typing_refresh_seconds * 1000),
        },
        peer,
        label="evolution_presence",
        headers={"apikey": settings.evolution_api_key},
        client=client,
    )


async def _send_telegram(
    peer: str,
    text: str,
    *,
    reply_markup: dict | None = None,
    client: httpx.AsyncClient | None = None,
) -> bool:
    """Send one or more messages via the Telegram Bot API.

    A ``reply_markup`` is attached to the **last** chunk only. Telegram renders
    a keyboard beneath whichever message carries it, so attaching it to every
    chunk of a long reply would stack an identical set of buttons under each
    one and leave the customer scrolling past three copies of the menu.
    """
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

    chunks = _chunk(text, TELEGRAM_MAX_CHARS)
    try:
        for index, chunk in enumerate(chunks):
            payload: dict[str, Any] = {"chat_id": chat_id, "text": chunk}
            if reply_markup is not None and index == len(chunks) - 1:
                payload["reply_markup"] = reply_markup
            try:
                response = await http_client.post(url, json=payload)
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
