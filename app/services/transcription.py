"""Voice-note transcription.

Voice notes are a large share of WhatsApp traffic in Egypt, and until this
existed they reached the worker as an empty turn: ``flush_session`` joins a
burst with ``if m.get("text")``, which drops a media-only message entirely, so a
customer who spoke got a reply to nothing at all. This turns the audio into the
text the rest of the pipeline already knows how to handle.

One transcription is two fetches and one call:

    1. Ask the channel for the audio. Telegram hands out a file path; Evolution
       returns the media already decrypted and base64-encoded.
    2. Send the bytes to Groq's Whisper endpoint, which is OpenAI-compatible.

Every failure raises ``TranscriptionError``, so a caller has one thing to catch.
Transcription is best-effort by design: a voice note that cannot be understood
is a reason to ask the customer to type, not a reason to fail the flush.
"""

import base64
import logging
import time
from typing import Any

import httpx

from app.core.config import settings
from app.services.llm import Provider, provider_registry

logger = logging.getLogger(__name__)

# Groq picks the container from the filename extension, and the channels do not
# name files in a way it accepts — Telegram calls an Ogg voice note ``.oga``,
# which Groq rejects. So the extension comes from this table, not from upstream.
_MIME_SUFFIX = {
    "audio/ogg": ".ogg",
    "audio/opus": ".ogg",
    "audio/mpeg": ".mp3",
    "audio/mp4": ".m4a",
    "audio/x-m4a": ".m4a",
    "audio/amr": ".amr",
    "audio/wav": ".wav",
    "audio/x-wav": ".wav",
    "audio/webm": ".webm",
    "audio/flac": ".flac",
}
_DEFAULT_MIME = "audio/ogg"


class TranscriptionError(RuntimeError):
    """Raised when a voice note could not be fetched or transcribed."""


def transcription_provider() -> Provider:
    """Resolve the provider that serves speech-to-text.

    Returns:
        The configured provider.

    Raises:
        TranscriptionError: If no provider is registered under the expected
            name, or it has no API key — both are configuration mistakes worth
            naming precisely rather than surfacing as a downstream 401.
    """
    provider = provider_registry().get("groq")
    if provider is None:
        raise TranscriptionError("no 'groq' provider is registered")
    if not provider.configured:
        raise TranscriptionError(
            "transcription provider 'groq' is not configured (set GROQ_API_KEY)"
        )
    return provider


def _scrub(message: str) -> str:
    """Remove configured credentials from a message before it is raised or logged.

    httpx attaches the request to its transport errors, and every Telegram URL
    carries the bot token in its path — so a connection failure would write a
    live credential into the worker log through this module's own error message.
    ``configure_logging`` mutes httpx's request logger, but that does not reach
    a message this module builds itself.

    Scrubbing here rather than at the log call because these messages travel:
    the flush path logs them, and a caller could surface them anywhere.

    Args:
        message: The text about to be raised or logged.

    Returns:
        The text with any configured credential replaced.
    """
    for secret in (
        settings.telegram_bot_token,
        settings.evolution_api_key,
        settings.groq_api_key,
    ):
        if secret:
            message = message.replace(secret, "<redacted>")
    return message


async def _request(
    client: httpx.AsyncClient,
    method: str,
    url: str,
    *,
    what: str,
    **kwargs: Any,
) -> httpx.Response:
    """Make one HTTP call, turning every failure into a ``TranscriptionError``.

    Args:
        client: HTTP client to use.
        method: HTTP method.
        url: Absolute URL.
        what: Short description of the call, used in the error message.
        **kwargs: Passed through to the request.

    Returns:
        The response, with a status guaranteed to be below 400.

    Raises:
        TranscriptionError: On a transport error or an error status.
    """
    try:
        response = await client.request(method, url, **kwargs)
    except httpx.HTTPError as exc:
        raise TranscriptionError(_scrub(f"{what} transport error: {exc}")) from exc
    if response.status_code >= 400:
        raise TranscriptionError(
            _scrub(f"{what} returned HTTP {response.status_code}: {response.text[:200]}")
        )
    return response


def _json(response: httpx.Response, *, what: str) -> dict[str, Any]:
    """Parse a JSON object body, naming the call if it is not one.

    Raises:
        TranscriptionError: If the body is not a JSON object.
    """
    try:
        payload = response.json()
    except ValueError as exc:
        raise TranscriptionError(f"{what} response was not JSON") from exc
    if not isinstance(payload, dict):
        raise TranscriptionError(f"{what} response was not a JSON object")
    return payload


def _audio_format(mime: str | None) -> tuple[str, str]:
    """Choose the filename and content type to upload.

    Args:
        mime: The MIME type the channel reported, if any.

    Returns:
        ``(filename, content_type)``.
    """
    normalized = (mime or "").split(";", 1)[0].strip().lower()
    suffix = _MIME_SUFFIX.get(normalized, ".ogg")
    return f"voice{suffix}", normalized or _DEFAULT_MIME


async def _fetch_telegram(
    raw: dict[str, Any], *, client: httpx.AsyncClient
) -> tuple[bytes, str, str]:
    """Download a Telegram voice note.

    Telegram hands out a temporary ``file_path`` rather than the bytes, and that
    path expires about an hour after ``getFile`` — so the two calls have to
    happen together, which is why this does both.

    Args:
        raw: The original Telegram message payload.
        client: HTTP client to use.

    Returns:
        ``(audio, filename, content_type)``.

    Raises:
        TranscriptionError: If the token is unset, the payload names no voice
            note, or either call fails.
    """
    if not settings.telegram_bot_token:
        raise TranscriptionError("TELEGRAM_BOT_TOKEN is not set (required to fetch media)")

    voice = raw.get("voice") or raw.get("audio") or {}
    file_id = voice.get("file_id")
    if not file_id:
        raise TranscriptionError("telegram payload carried no voice file_id")

    token = settings.telegram_bot_token
    api = f"https://api.telegram.org/bot{token}"
    what = "telegram getFile"
    payload = _json(
        await _request(
            client, "GET", f"{api}/getFile", what=what, params={"file_id": file_id}
        ),
        what=what,
    )
    file_path = (payload.get("result") or {}).get("file_path")
    if not file_path:
        raise TranscriptionError(
            f"telegram getFile carried no file_path: {str(payload)[:200]}"
        )

    # The token goes after ``/file/`` here and there is no method name — the
    # download endpoint is ``/file/bot<token>/<path>``, while every other call
    # is ``/bot<token>/<method>``. Assembling it from the same base as ``getFile``
    # is a 404 on every voice note, and Telegram's 404 body gives no hint which
    # of the two shapes it wanted.
    download = await _request(
        client,
        "GET",
        f"https://api.telegram.org/file/bot{token}/{file_path}",
        what="telegram file download",
    )
    filename, content_type = _audio_format(voice.get("mime_type"))
    return download.content, filename, content_type


async def _fetch_evolution(
    raw: dict[str, Any], *, client: httpx.AsyncClient
) -> tuple[bytes, str, str]:
    """Download a WhatsApp voice note through Evolution.

    Evolution is asked for the media rather than following the ``url`` in the
    payload: WhatsApp serves media encrypted, and this endpoint is what
    decrypts it.

    Args:
        raw: The original Evolution webhook payload.
        client: HTTP client to use.

    Returns:
        ``(audio, filename, content_type)``.

    Raises:
        TranscriptionError: If the API key is unset, the payload carries no
            message key, the call fails, or the response holds no audio.
    """
    if not settings.evolution_api_key:
        raise TranscriptionError("EVOLUTION_API_KEY is not set (required to fetch media)")

    data = raw.get("data") or {}
    key = data.get("key") or {}
    if not key.get("id"):
        raise TranscriptionError("evolution payload carried no message key")
    message = data.get("message") or {}
    reported = (message.get("audioMessage") or {}).get("mimetype")

    what = "evolution getBase64FromMediaMessage"
    response = await _request(
        client,
        "POST",
        f"{settings.evolution_api_url.rstrip('/')}"
        f"/chat/getBase64FromMediaMessage/{settings.evolution_instance_name}",
        what=what,
        headers={"apikey": settings.evolution_api_key},
        json={"message": {"key": key, "message": message}, "convertToMp4": False},
    )
    payload = _json(response, what=what)

    encoded = payload.get("base64")
    if not isinstance(encoded, str) or not encoded:
        # Naming the keys is the whole point. This response shape varies between
        # Evolution versions, so "carried no base64" alone would send someone
        # hunting through this client for a bug that is really a field name.
        raise TranscriptionError(
            "evolution response carried no base64 field; keys present: "
            f"{', '.join(sorted(payload)) or 'none'}"
        )
    try:
        audio = base64.b64decode(encoded, validate=True)
    except ValueError as exc:
        # binascii.Error is a ValueError subclass, so this covers both.
        raise TranscriptionError(f"evolution returned undecodable base64: {exc}") from exc

    filename, content_type = _audio_format(payload.get("mimetype") or reported)
    return audio, filename, content_type


async def _transcribe_audio(
    audio: bytes,
    filename: str,
    content_type: str,
    *,
    client: httpx.AsyncClient,
) -> str:
    """Send audio to the provider and return the transcript.

    Raises:
        TranscriptionError: If the provider is unconfigured or returns nothing
            usable.
    """
    provider = transcription_provider()
    what = "groq transcription"
    response = await _request(
        client,
        "POST",
        f"{provider.base_url.rstrip('/')}/audio/transcriptions",
        what=what,
        headers={"Authorization": f"Bearer {provider.api_key}"},
        files={"file": (filename, audio, content_type)},
        data={
            "model": settings.groq_whisper_model,
            "language": settings.stt_language,
        },
    )
    text = _json(response, what=what).get("text")
    if not isinstance(text, str):
        raise TranscriptionError(
            f"groq response carried no text field: {str(response.text)[:200]}"
        )
    return text.strip()


async def transcribe(
    message: dict[str, Any], *, client: httpx.AsyncClient | None = None
) -> str:
    """Transcribe one buffered inbound voice message.

    Args:
        message: A buffered ``InboundMessage`` dump. Its ``raw`` field holds the
            original channel payload, which is where the media reference lives.
        client: Injected HTTP client (used by tests); one is created if omitted.

    Returns:
        The transcript, never blank — an empty result raises, so a caller never
        has to tell "the customer was silent" apart from "this failed".

    Raises:
        TranscriptionError: If transcription is disabled, the channel is
            unsupported, the media cannot be fetched, or the provider returns
            nothing usable.
    """
    if not settings.stt_enabled:
        raise TranscriptionError("speech-to-text is disabled (STT_ENABLED)")

    channel = message.get("channel")
    raw = message.get("raw")
    if not isinstance(raw, dict) or not raw:
        raise TranscriptionError("buffered message carried no raw payload to read media from")

    owns_client = client is None
    http_client = client or httpx.AsyncClient(timeout=settings.stt_timeout_seconds)
    started = time.monotonic()
    try:
        if channel == "telegram":
            audio, filename, content_type = await _fetch_telegram(raw, client=http_client)
        elif channel in ("evolution", "whatsapp"):
            audio, filename, content_type = await _fetch_evolution(raw, client=http_client)
        else:
            raise TranscriptionError(f"channel {channel!r} has no voice-note support")

        # Checked after the fetch rather than before: the size is only known once
        # the channel has answered, and refusing here still avoids uploading it.
        if len(audio) > settings.stt_max_audio_bytes:
            raise TranscriptionError(
                f"voice note is {len(audio)} bytes, over the "
                f"{settings.stt_max_audio_bytes}-byte limit"
            )
        if not audio:
            raise TranscriptionError("channel returned an empty audio file")

        text = await _transcribe_audio(
            audio, filename, content_type, client=http_client
        )
    finally:
        if owns_client:
            await http_client.aclose()

    if not text:
        raise TranscriptionError("provider returned an empty transcript")

    logger.info(
        "transcribe.ok channel=%s bytes=%d chars=%d seconds=%.1f",
        channel,
        len(audio),
        len(text),
        time.monotonic() - started,
    )
    return text
