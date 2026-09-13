"""Voice-note transcription tests.

The transcriber is two channel fetches and one upload, and each step has its own
way of failing quietly: a media reference that is not where the payload says, a
provider that answers 200 with something that is not a transcript, an Evolution
response whose shape differs by version. Every one of those reaching the caller
as an empty string would be indistinguishable from a customer who said nothing,
so each is asserted to raise instead.
"""

import base64
import json
import re
from collections.abc import AsyncIterator

import httpx
import pytest

from app.core.config import settings
from app.services.transcription import TranscriptionError, transcribe
from tests.conftest import buffered_voice

TELEGRAM_AUDIO = b"OggS-fake-telegram-voice-bytes"
EVOLUTION_AUDIO = b"OggS-fake-evolution-voice-bytes"
GROQ_TEXT = "عايز أعرف مواعيد العمل"


@pytest.fixture
def voice_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """Credentials, so the fetch steps get past their own guards.

    Both channel reads and the provider read their key from settings, so a suite
    that never set one would pass every failure test for the wrong reason.
    """
    monkeypatch.setattr(settings, "telegram_bot_token", "12345:TEST-TOKEN")
    monkeypatch.setattr(settings, "evolution_api_key", "test-evolution-key")
    monkeypatch.setattr(settings, "groq_api_key", "gsk-test-key")


class Recorder:
    """Answers every host this module calls, and records what was asked.

    One transport for the whole chain rather than one per step, because what
    goes wrong in production is usually the sequence — a fetch that quietly
    returns nothing and is then uploaded anyway.
    """

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.responses: dict[str, httpx.Response] = {}
        self.raise_on: Exception | None = None

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if self.raise_on is not None:
            raise self.raise_on
        url = str(request.url)
        for needle, response in self.responses.items():
            if needle in url:
                return response
        if "/audio/transcriptions" in url:
            return httpx.Response(200, json={"text": GROQ_TEXT})
        if "/getFile" in url:
            return httpx.Response(
                200, json={"ok": True, "result": {"file_path": "voice/file_1.oga"}}
            )
        # ``/file/bot<token>/<path>`` — the token comes after ``/file/`` here,
        # unlike every other Telegram method. Matching too loosely is how the
        # client's own mistake went unnoticed the first time.
        if "/file/bot" in url:
            return httpx.Response(200, content=TELEGRAM_AUDIO)
        if "getBase64FromMediaMessage" in url:
            return httpx.Response(
                200, json={"base64": base64.b64encode(EVOLUTION_AUDIO).decode()}
            )
        # An unexpected call is a bug in the client, not a test setup problem,
        # so it surfaces as a failure rather than as a mysteriously empty reply.
        raise AssertionError(f"unexpected request: {url}")

    @property
    def urls(self) -> list[str]:
        """Every URL requested, in order."""
        return [str(request.url) for request in self.requests]


@pytest.fixture
async def recorder(
    voice_credentials: None,
) -> AsyncIterator[tuple[Recorder, httpx.AsyncClient]]:
    """A recording transport, wired into an httpx client."""
    recorder = Recorder()
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(recorder.handler)
    ) as client:
        yield recorder, client


class TestTelegram:
    """Fetching a Telegram voice note: getFile, then the file itself."""

    async def test_a_voice_note_becomes_its_transcript(self, recorder) -> None:
        """The two-step fetch runs in order and the audio reaches the provider."""
        rec, client = recorder

        text = await transcribe(buffered_voice("telegram"), client=client)

        assert text == GROQ_TEXT
        assert "/getFile" in rec.urls[0]
        # Pinned exactly, because the two telegram URL shapes are easy to
        # confuse and a 404 from the wrong one reads as an auth failure.
        assert rec.urls[1] == (
            f"https://api.telegram.org/file/bot{settings.telegram_bot_token}"
            "/voice/file_1.oga"
        )
        assert "/audio/transcriptions" in rec.urls[2]

    async def test_the_upload_names_the_model_and_the_language(self, recorder) -> None:
        """Whisper is told the language rather than left to detect it.

        A short Egyptian-Arabic clip gives detection little to work with, and
        the wrong language here is a confident transcript of something nobody
        said — worse than a failure, because nothing downstream can tell.
        """
        rec, client = recorder

        await transcribe(buffered_voice("telegram"), client=client)

        upload = rec.requests[-1]
        assert upload.headers["authorization"] == "Bearer gsk-test-key"
        assert upload.headers["content-type"].startswith("multipart/form-data")
        # The wire format of the multipart body, which is the only place the
        # model and language settings are observable.
        body = upload.content.lower()
        model = settings.groq_whisper_model.encode()
        assert b'name="model"' in body and model in body
        assert b'name="language"' in body
        spelled_out = rb'name="language".*?\r\n\r\n' + settings.stt_language.encode()
        assert re.search(spelled_out, body)

    async def test_the_upload_is_named_for_the_container_groq_expects(
        self, recorder
    ) -> None:
        """The filename decides the container, so upstream's name cannot be used.

        Telegram calls an Ogg voice note ``file_1.oga``, and Groq rejects that
        extension — a 400 on every voice note, from a name nobody chose.
        """
        rec, client = recorder

        await transcribe(buffered_voice("telegram"), client=client)

        body = rec.requests[-1].content.lower()
        assert b'filename="voice.ogg"' in body
        assert b"audio/ogg" in body


class TestEvolution:
    """Fetching a WhatsApp voice note: Evolution decrypts the media for us."""

    async def test_media_is_requested_by_message_key(self, recorder) -> None:
        """The key identifies the message; the URL identifies the instance."""
        rec, client = recorder

        text = await transcribe(buffered_voice("evolution"), client=client)

        assert text == GROQ_TEXT
        assert "getBase64FromMediaMessage" in rec.urls[0]
        assert settings.evolution_instance_name in rec.urls[0]
        assert rec.requests[0].headers["apikey"] == "test-evolution-key"
        sent = json.loads(rec.requests[0].content)
        assert sent["message"]["key"]["id"] == "VOICE123"

    async def test_the_decrypted_audio_is_what_gets_uploaded(self, recorder) -> None:
        """The bytes come from the response, not from the URL in the payload.

        WhatsApp serves media encrypted; following that URL would upload
        ciphertext and earn a transcript of noise.
        """
        rec, client = recorder

        await transcribe(buffered_voice("evolution"), client=client)

        assert EVOLUTION_AUDIO in rec.requests[-1].content

    async def test_a_response_without_base64_names_the_keys_it_saw(
        self, recorder
    ) -> None:
        """Evolution's response shape varies by version, so a mismatch has to say so.

        "carried no base64" alone sends the reader through this client looking
        for a bug that is really a field name upstream.
        """
        rec, client = recorder
        rec.responses["getBase64FromMediaMessage"] = httpx.Response(
            200, json={"mimetype": "audio/ogg", "message": {"audioMessage": {}}}
        )

        with pytest.raises(TranscriptionError) as excinfo:
            await transcribe(buffered_voice("evolution"), client=client)

        assert "base64" in str(excinfo.value)
        assert "mimetype" in str(excinfo.value)
        assert "message" in str(excinfo.value)
        # And nothing was uploaded: an empty transcript must not become a turn.
        assert not any("/audio/transcriptions" in url for url in rec.urls)


class TestFailures:
    """Every failure is one exception type, so a caller has one thing to catch."""

    async def test_a_transport_error_is_a_transcription_error(self, recorder) -> None:
        rec, client = recorder
        rec.raise_on = httpx.ConnectError("connection refused")

        with pytest.raises(TranscriptionError, match="transport error"):
            await transcribe(buffered_voice("telegram"), client=client)

    async def test_an_error_status_is_a_transcription_error(self, recorder) -> None:
        rec, client = recorder
        rec.responses["/getFile"] = httpx.Response(401, json={"ok": False})

        with pytest.raises(TranscriptionError, match="HTTP 401"):
            await transcribe(buffered_voice("telegram"), client=client)

    async def test_a_transport_error_does_not_leak_the_bot_token(
        self, recorder
    ) -> None:
        """Every Telegram URL carries the token, and httpx puts the URL in the error.

        This project has already written a live token into a log file once, via
        httpx's own request logging. A transport failure is the same exposure
        through a different door — the one that opens precisely when something
        is broken and someone is reading the logs.
        """
        rec, client = recorder
        rec.raise_on = httpx.ConnectError(
            "connection refused for "
            f"https://api.telegram.org/bot{settings.telegram_bot_token}/getFile"
        )

        with pytest.raises(TranscriptionError) as excinfo:
            await transcribe(buffered_voice("telegram"), client=client)

        assert settings.telegram_bot_token not in str(excinfo.value)
        assert "<redacted>" in str(excinfo.value)

    async def test_a_non_json_body_is_a_transcription_error(self, recorder) -> None:
        """A proxy or an outage page returns 200 with HTML."""
        rec, client = recorder
        rec.responses["/audio/transcriptions"] = httpx.Response(
            200, text="<html>gateway</html>"
        )

        with pytest.raises(TranscriptionError, match="not JSON"):
            await transcribe(buffered_voice("telegram"), client=client)

    async def test_a_body_without_a_text_field_is_a_transcription_error(
        self, recorder
    ) -> None:
        rec, client = recorder
        rec.responses["/audio/transcriptions"] = httpx.Response(200, json={"ok": True})

        with pytest.raises(TranscriptionError, match="no text field"):
            await transcribe(buffered_voice("telegram"), client=client)

    async def test_a_blank_transcript_is_a_failure_not_an_empty_turn(
        self, recorder
    ) -> None:
        """Whisper answers silence with whitespace, and whitespace is not a reply.

        Returned as-is it would become a user turn with nothing in it — the
        exact empty turn this whole change exists to remove.
        """
        rec, client = recorder
        rec.responses["/audio/transcriptions"] = httpx.Response(
            200, json={"text": "   "}
        )

        with pytest.raises(TranscriptionError, match="empty transcript"):
            await transcribe(buffered_voice("telegram"), client=client)

    async def test_an_oversized_note_is_refused_before_it_is_uploaded(
        self, recorder, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """The size is only known after the fetch, so the refusal happens there.

        Learning it from the provider instead means paying to upload the whole
        file to be told it was too big.
        """
        rec, client = recorder
        monkeypatch.setattr(settings, "stt_max_audio_bytes", 4)

        with pytest.raises(TranscriptionError, match="over the 4-byte limit"):
            await transcribe(buffered_voice("telegram"), client=client)

        assert not any("/audio/transcriptions" in url for url in rec.urls)

    async def test_a_payload_with_no_media_reference_is_refused(self, recorder) -> None:
        """A payload that is not what it claimed to be must not fetch anything."""
        rec, client = recorder
        message = buffered_voice("telegram")
        message["raw"] = {"message_id": 70, "chat": {"id": 555000999}}

        with pytest.raises(TranscriptionError, match="file_id"):
            await transcribe(message, client=client)

        assert rec.requests == []

    async def test_a_message_with_no_raw_payload_is_refused(self, recorder) -> None:
        rec, client = recorder

        with pytest.raises(TranscriptionError, match="no raw payload"):
            await transcribe({"channel": "telegram", "text": ""}, client=client)

        assert rec.requests == []

    async def test_an_unknown_channel_is_refused(self, recorder) -> None:
        rec, client = recorder
        message = buffered_voice("telegram")
        message["channel"] = "carrier-pigeon"

        with pytest.raises(TranscriptionError, match="no voice-note support"):
            await transcribe(message, client=client)

        assert rec.requests == []

    async def test_the_kill_switch_stops_before_any_call(
        self, recorder, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """STT_ENABLED=false must mean no traffic, not a slower failure."""
        rec, client = recorder
        monkeypatch.setattr(settings, "stt_enabled", False)

        with pytest.raises(TranscriptionError, match="disabled"):
            await transcribe(buffered_voice("telegram"), client=client)

        assert rec.requests == []

    async def test_a_missing_provider_key_is_named(
        self, recorder, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """A configuration mistake should read as one, not as a downstream 401."""
        rec, client = recorder
        monkeypatch.setattr(settings, "groq_api_key", "")

        with pytest.raises(TranscriptionError, match="GROQ_API_KEY"):
            await transcribe(buffered_voice("telegram"), client=client)

        assert not any("/audio/transcriptions" in url for url in rec.urls)

    async def test_a_missing_channel_token_is_named(
        self, recorder, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Fetching the media needs the bot token, independently of the provider."""
        rec, client = recorder
        monkeypatch.setattr(settings, "telegram_bot_token", "")

        with pytest.raises(TranscriptionError, match="TELEGRAM_BOT_TOKEN"):
            await transcribe(buffered_voice("telegram"), client=client)

        assert rec.requests == []
