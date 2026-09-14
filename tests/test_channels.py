"""Outbound delivery payloads.

``_send_telegram`` is the only place a keyboard can be attached, and the shape
it builds is what Telegram accepts or rejects — a wrong key is a 400 and the
message is simply not delivered, with nothing in the reply path to notice. So
these tests drive the real function against a mock transport and assert the
exact JSON body, the same way ``tests/test_transcription.py`` does for the
request the transcriber builds.

The negative case matters as much as the positive one: a tenant with no menu
must send no ``reply_markup`` at all, because Telegram rejects an empty
``inline_keyboard`` outright.
"""

from collections.abc import AsyncIterator

import httpx
import pytest

from app.core.config import settings
from app.services.bot_menu import BotConfig, MenuItem, telegram_keyboard
from app.services.channels import answer_callback_query, send_reply

PEER = "555000999"
MENU = (
    MenuItem(label="المنيو", question="ايه المنيو؟"),
    MenuItem(label="المواعيد", question="ايه مواعيد العمل؟"),
    MenuItem(label="الحجز", question="إزاي أحجز؟"),
)


@pytest.fixture
def telegram_credentials(monkeypatch: pytest.MonkeyPatch) -> None:
    """A token, so the send path gets past its own guard."""
    monkeypatch.setattr(settings, "telegram_bot_token", "12345:TEST-TOKEN")


class Recorder:
    """Answers every call and records the request that was made."""

    def __init__(self, status: int = 200) -> None:
        self.requests: list[httpx.Request] = []
        self.status = status

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        return httpx.Response(self.status, json={"ok": self.status < 400})

    @property
    def bodies(self) -> list[dict]:
        import json

        return [json.loads(request.content) for request in self.requests]

    @property
    def methods(self) -> list[str]:
        """The Bot API method each request called, from the URL."""
        return [str(request.url).rsplit("/", 1)[-1] for request in self.requests]


@pytest.fixture
async def recorder() -> AsyncIterator[Recorder]:
    """A recording transport wrapped in a client that is always closed."""
    rec = Recorder()
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(rec.handler)
    ) as client:
        rec.client = client  # type: ignore[attr-defined]
        yield rec


class TestKeyboardDelivery:
    """The ``sendMessage`` body when a menu is attached."""

    async def test_the_keyboard_is_attached_to_the_message(
        self, telegram_credentials, recorder
    ) -> None:
        """The exact payload Telegram receives."""
        keyboard = telegram_keyboard(MENU)
        assert keyboard is not None

        sent = await send_reply(
            "telegram", PEER, "أهلاً", reply_markup=keyboard, client=recorder.client
        )

        assert sent is True
        assert recorder.methods == ["sendMessage"]
        body = recorder.bodies[0]
        assert body["chat_id"] == int(PEER)
        assert body["text"] == "أهلاً"
        assert body["reply_markup"] == {
            "inline_keyboard": [
                [
                    {"text": "المنيو", "callback_data": "m:0"},
                    {"text": "المواعيد", "callback_data": "m:1"},
                ],
                [{"text": "الحجز", "callback_data": "m:2"}],
            ]
        }

    async def test_no_menu_means_no_reply_markup_key(
        self, telegram_credentials, recorder
    ) -> None:
        """Absent, not null.

        Telegram rejects an empty ``inline_keyboard``, and sending
        ``reply_markup: null`` would be a body it never sees from a client that
        means to send no keyboard.
        """
        await send_reply("telegram", PEER, "أهلاً", client=recorder.client)
        assert "reply_markup" not in recorder.bodies[0]

    async def test_a_long_reply_gets_one_keyboard_not_three(
        self, telegram_credentials, recorder
    ) -> None:
        """Only the last chunk carries it.

        A keyboard is rendered beneath the message that carries it, so
        attaching it to every chunk would stack identical menus down the chat
        and leave the customer scrolling past all of them.
        """
        keyboard = telegram_keyboard(MENU)
        long_text = "س" * 9000  # three chunks at the 4096-character cap

        await send_reply(
            "telegram", PEER, long_text, reply_markup=keyboard, client=recorder.client
        )

        bodies = recorder.bodies
        assert len(bodies) == 3
        assert [("reply_markup" in body) for body in bodies] == [False, False, True]
        assert bodies[-1]["reply_markup"] == keyboard

    async def test_a_rejected_message_is_reported_not_raised(
        self, telegram_credentials, monkeypatch
    ) -> None:
        """A 400 from Telegram is a delivery failure, not a crash.

        The burst is already drained, so an exception here would fail the job
        and produce a retry that finds nothing to send.
        """
        rec = Recorder(status=400)
        async with httpx.AsyncClient(
            transport=httpx.MockTransport(rec.handler)
        ) as client:
            sent = await send_reply(
                "telegram",
                PEER,
                "أهلاً",
                reply_markup=telegram_keyboard(MENU),
                client=client,
            )
        assert sent is False


class TestEvolutionRendering:
    """WhatsApp gets the menu in the message, not in a keyboard."""

    async def test_the_menu_is_text_and_no_markup_is_sent(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        """Evolution's interactive list is a different API surface.

        Until its payload is confirmed against the running instance, the menu
        is sent as text through the call that is already proven in production.
        """
        monkeypatch.setattr(settings, "evolution_api_key", "test-evolution-key")
        rec = Recorder()
        config = BotConfig(
            welcome="أهلاً", menu=MENU, short_description="s", description="d"
        )
        from app.services.bot_menu import render_greeting

        text, keyboard = render_greeting(config, channel="evolution", text=config.welcome)
        assert keyboard is None

        async with httpx.AsyncClient(
            transport=httpx.MockTransport(rec.handler)
        ) as client:
            await send_reply("evolution", PEER, text, client=client)

        body = rec.bodies[0]
        assert "المنيو" in body["text"]
        assert "reply_markup" not in body
        # The bare number, not the JID the conversation is stored under.
        assert body["number"] == PEER


class TestAnswerCallbackQuery:
    """Stopping the client's spinner."""

    async def test_the_callback_is_acknowledged(
        self, telegram_credentials, recorder
    ) -> None:
        answered = await answer_callback_query("CALLBACK-1", client=recorder.client)

        assert answered is True
        assert recorder.methods == ["answerCallbackQuery"]
        assert recorder.bodies[0] == {"callback_query_id": "CALLBACK-1"}

    async def test_an_optional_notice_is_included_when_given(
        self, telegram_credentials, recorder
    ) -> None:
        await answer_callback_query(
            "CALLBACK-1", text="ثانية واحدة", client=recorder.client
        )
        assert recorder.bodies[0]["text"] == "ثانية واحدة"

    async def test_without_a_token_nothing_is_sent(
        self, monkeypatch: pytest.MonkeyPatch, recorder
    ) -> None:
        """A half-configured deployment must not build a request with an empty
        token in the URL — that would be a live call to ``/bot/sendMessage``."""
        monkeypatch.setattr(settings, "telegram_bot_token", "")
        assert await answer_callback_query("CALLBACK-1", client=recorder.client) is False
        assert recorder.requests == []
