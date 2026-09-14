"""Bot commands: what counts as one, and what each one answers.

The behaviour that matters most here is negative. Before commands existed,
``/start`` was buffered like any other text and answered by the model, so the
first thing most visitors send cost a full model call and half a minute to
answer the literal string ``/start``. These tests pin that it no longer reaches
the buffer — and that a slash the bot does not recognise still does, because a
customer typing one must never be met with silence.
"""

import time
from uuid import UUID

import pytest

from app.services.bot_menu import HELP_TEXT, BotConfig, MenuItem, telegram_keyboard
from app.services.commands import (
    HANDLE_COMMAND_TASK,
    HANDLE_MENU_TAP_TASK,
    enqueue_command,
    enqueue_menu_tap,
    is_known_command,
    parse_command,
    render_command,
)
from tests.conftest import TEST_CHANNEL, TEST_PEER, queued_jobs

CONFIG = BotConfig(
    welcome="أهلاً بيك في مطعم النخيل",
    menu=(
        MenuItem(label="المنيو", question="ايه المنيو؟"),
        MenuItem(label="المواعيد", question="ايه مواعيد العمل؟"),
    ),
    short_description="مساعد",
    description="وصف",
)


class TestParseCommand:
    """What Telegram sends, and what a customer types by accident."""

    @pytest.mark.parametrize(
        "text,expected",
        [
            ("/start", "start"),
            ("/menu", "menu"),
            ("/help", "help"),
            # Telegram appends the bot's username in groups. Without stripping
            # it, the command would be unknown in exactly the chats where the
            # menu is hardest to find.
            ("/start@velox_ai_bot0_bot", "start"),
            ("/START@Velox_Ai_Bot0_Bot", "start"),
            ("/Start", "start"),
            ("  /start  ", "start"),
            # A t.me deep link arrives as "/start payload".
            ("/start promo2026", "start"),
            ("/help@velox_ai_bot0_bot extra", "help"),
        ],
    )
    def test_commands_are_recognised(self, text: str, expected: str) -> None:
        assert parse_command(text) == expected

    @pytest.mark.parametrize(
        "text",
        [
            "",
            "   ",
            "مرحبا",
            "عايز أطلب /start",  # a slash mid-sentence is not a command
            "hello /start",
            "/",
            "//",
            "/ start",
            "1",
            "/" + "a" * 33,  # longer than any real command name
        ],
    )
    def test_non_commands_are_left_alone(self, text: str) -> None:
        """Everything here must reach the model as ordinary text."""
        assert parse_command(text) is None


class TestKnownCommands:
    """Which commands the bot answers itself."""

    def test_the_documented_three_are_known(self) -> None:
        assert all(is_known_command(c) for c in ("start", "menu", "help"))

    def test_an_unknown_slash_is_not_a_command(self) -> None:
        """``/foo`` falls through to the reply path.

        The alternative — answering every unrecognised slash with a canned
        "unknown command" — turns a customer's typo into a dead end.
        """
        assert not is_known_command("foo")
        assert not is_known_command("")


class TestRenderCommand:
    """What each command sends."""

    def test_start_sends_the_welcome_and_the_keyboard(self) -> None:
        text, keyboard = render_command(CONFIG, "start", channel="telegram")
        assert text == CONFIG.welcome
        assert keyboard == telegram_keyboard(CONFIG.menu)

    def test_menu_is_the_same_thing_as_start(self) -> None:
        """Both are what a customer reaches for; making them differ would
        mean one of them is wrong."""
        assert render_command(CONFIG, "menu", channel="telegram") == render_command(
            CONFIG, "start", channel="telegram"
        )

    def test_help_explains_rather_than_greets(self) -> None:
        text, keyboard = render_command(CONFIG, "help", channel="telegram")
        assert text == HELP_TEXT
        assert keyboard is not None, "help is about the buttons; show them"

    def test_a_menu_less_tenant_gets_no_keyboard(self) -> None:
        bare = BotConfig(
            welcome="أهلاً", menu=(), short_description="s", description="d"
        )
        _, keyboard = render_command(bare, "start", channel="telegram")
        assert keyboard is None

    def test_whatsapp_gets_the_menu_inside_the_message(self) -> None:
        text, keyboard = render_command(CONFIG, "start", channel="evolution")
        assert keyboard is None
        assert "المنيو" in text and "المواعيد" in text


class TestEnqueue:
    """What the webhook puts on the queue."""

    async def test_a_command_is_queued_immediately(
        self, tenant_id: UUID, client
    ) -> None:
        """No debounce delay: there is nothing to wait for.

        A deferred command would make a tapped button feel broken, and a
        command joining a burst would bundle «المواعيد» and «الحجز» into one
        turn — asking the model a question nobody asked.
        """
        started_ms = time.time() * 1000
        await enqueue_command(str(tenant_id), TEST_CHANNEL, TEST_PEER, "start")

        jobs = await queued_jobs()
        assert [job["function"] for job in jobs] == [HANDLE_COMMAND_TASK]
        assert jobs[0]["args"] == [str(tenant_id), TEST_CHANNEL, TEST_PEER, "start"]
        # A debounced job would be scored at now + debounce_seconds (2500ms).
        # This is what distinguishes "queued" from "queued for later".
        assert jobs[0]["due_ms"] - started_ms < 1000

    async def test_a_menu_tap_carries_its_callback_id(self, tenant_id: UUID) -> None:
        """The worker needs it to stop the client's spinner."""
        await enqueue_menu_tap(
            str(tenant_id), "telegram", TEST_PEER, "CALLBACK-7", "m:1"
        )
        jobs = await queued_jobs()
        assert [job["function"] for job in jobs] == [HANDLE_MENU_TAP_TASK]
        assert jobs[0]["args"] == [
            str(tenant_id),
            "telegram",
            TEST_PEER,
            "CALLBACK-7",
            "m:1",
        ]
