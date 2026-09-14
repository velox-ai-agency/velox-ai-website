"""Reading and rendering a tenant's bot presentation.

The content lives in ``tenant.settings["bot"]``, which is owner-editable JSON
with no schema behind it. That makes the parsing the risky part: whatever an
owner types lands here, and a live demo must not go dark because a menu entry
was written as a string instead of an object. Most of what follows pins that —
the rest pins the rendering, where a wrong index would ask a customer a
question they never chose.
"""

import pytest

from app.models.tenant import Tenant
from app.services.bot_menu import (
    MAX_MENU_ITEMS,
    BotConfig,
    MenuItem,
    callback_data,
    default_welcome,
    load_bot_config,
    menu_as_text,
    parse_menu_rows,
    question_for,
    render_greeting,
    telegram_keyboard,
)


def make_tenant(settings: object = None, name: str = "مطعم النخيل") -> Tenant:
    """A tenant carrying given settings JSON, never persisted.

    ``settings`` is typed loosely on purpose: half these tests exist to prove
    that a value of the wrong shape is survived rather than raised on.
    """
    return Tenant(name=name, slug="t", settings=settings)  # type: ignore[arg-type]


class TestDefaults:
    """What a tenant with no configuration at all still gets."""

    def test_missing_config_still_names_the_business(self) -> None:
        """No ``bot`` key is the common case, not an error.

        The greeting a visitor gets must at least say where they are, or the
        bot is indistinguishable from every other bot they have opened.
        """
        config = load_bot_config(make_tenant(None))
        assert "مطعم النخيل" in config.welcome
        assert config.menu == ()

    def test_blank_welcome_falls_back_rather_than_sending_nothing(self) -> None:
        """An owner who emptied the box gets the default, not a silent bot."""
        config = load_bot_config(make_tenant({"bot": {"welcome": "   "}}))
        assert config.welcome == default_welcome(make_tenant({"bot": {"welcome": "   "}}))

    def test_profile_blurbs_default_from_the_tenant_name(self) -> None:
        """The Telegram profile is never empty, even unconfigured."""
        config = load_bot_config(make_tenant(None))
        assert "مطعم النخيل" in config.short_description
        assert "مطعم النخيل" in config.description


class TestMalformedConfig:
    """Shapes an owner can produce by hand-editing JSON, or a bad migration."""

    @pytest.mark.parametrize(
        "settings",
        [
            {"bot": "not an object"},
            {"bot": []},
            {"bot": {"menu": "not a list"}},
            {"bot": {"menu": [123, None, True]}},
            {"bot": {"menu": [{"question": "بلا عنوان"}]}},
            {"bot": {"welcome": 42, "menu": [{"label": ""}]}},
        ],
    )
    def test_nothing_raises_and_a_usable_greeting_survives(self, settings: object) -> None:
        """A bad shape costs the menu, never the greeting.

        Failing here would mean an owner's typo takes their bot offline — and
        the symptom would be silence, which points at nothing.
        """
        config = load_bot_config(make_tenant(settings))
        assert config.welcome
        assert isinstance(config.menu, tuple)

    def test_settings_that_is_not_a_dict_is_survived(self) -> None:
        """The column is JSON: it can hold a list."""
        config = load_bot_config(make_tenant(["not", "a", "dict"]))  # type: ignore[arg-type]
        assert config.welcome

    def test_unusable_entries_are_dropped_and_the_rest_kept(self) -> None:
        """One bad row does not discard the good ones around it."""
        config = load_bot_config(
            make_tenant(
                {
                    "bot": {
                        "menu": [
                            {"label": "المواعيد", "question": "ايه مواعيد العمل؟"},
                            {"question": "سؤال بلا زرار"},
                            "التوصيل",
                        ]
                    }
                }
            )
        )
        assert [item.label for item in config.menu] == ["المواعيد", "التوصيل"]


class TestMenuParsing:
    """Turning stored JSON into usable menu items."""

    def test_label_without_a_question_asks_the_label(self) -> None:
        """A half-filled row is still a working button.

        Asking the label verbatim retrieves on the same words the customer
        just read, which is a far better outcome than dropping the row.
        """
        config = load_bot_config(
            make_tenant({"bot": {"menu": [{"label": "المنيو"}]}})
        )
        assert config.menu[0].question == "المنيو"

    def test_a_bare_string_is_both_label_and_question(self) -> None:
        """Hand-written settings blobs are allowed the shorthand."""
        config = load_bot_config(make_tenant({"bot": {"menu": ["الحجز"]}}))
        assert config.menu[0] == MenuItem(label="الحجز", question="الحجز")

    def test_surplus_items_are_dropped_at_the_limit(self) -> None:
        """A wall of buttons is not a menu.

        The cap is asserted rather than the rendering, because the rendering
        would happily draw forty rows — the limit exists to stop it.
        """
        menu = [{"label": f"خدمة {i}", "question": f"سؤال {i}"} for i in range(20)]
        config = load_bot_config(make_tenant({"bot": {"menu": menu}}))
        assert len(config.menu) == MAX_MENU_ITEMS
        assert config.menu[0].label == "خدمة 0"


class TestKeyboard:
    """The Telegram inline keyboard."""

    def test_no_menu_means_no_keyboard(self) -> None:
        """Absent, not empty: Telegram rejects an empty inline_keyboard."""
        assert telegram_keyboard(()) is None

    def test_buttons_are_indexed_not_labelled(self) -> None:
        """Telegram caps callback_data at 64 bytes; a label can exceed it."""
        menu = (MenuItem(label="المنيو والأسعار والتوصيل", question="q"),)
        keyboard = telegram_keyboard(menu)
        assert keyboard is not None
        button = keyboard["inline_keyboard"][0][0]
        assert button == {"text": "المنيو والأسعار والتوصيل", "callback_data": "m:0"}
        assert len(button["callback_data"]) < 64

    def test_two_buttons_per_row(self) -> None:
        """Rows of two read as a menu on a phone; longer rows wrap badly."""
        menu = tuple(MenuItem(label=f"b{i}", question=f"q{i}") for i in range(5))
        keyboard = telegram_keyboard(menu)
        assert keyboard is not None
        assert [len(row) for row in keyboard["inline_keyboard"]] == [2, 2, 1]

    def test_every_button_round_trips_to_its_own_question(self) -> None:
        """The encoder and the decoder have to agree, index for index."""
        menu = tuple(MenuItem(label=f"b{i}", question=f"q{i}") for i in range(5))
        for index, item in enumerate(menu):
            assert question_for(menu, callback_data(index)) == item.question


class TestQuestionFor:
    """Resolving a tap back to a question."""

    def test_out_of_range_is_refused(self) -> None:
        """The menu was edited between the keyboard being sent and the tap.

        Answering anyway would ask the item now at that position — a real
        question, but not the one the customer chose.
        """
        menu = (MenuItem(label="أ", question="س"),)
        assert question_for(menu, "m:1") is None

    def test_negative_index_is_refused(self) -> None:
        """``menu[-1]`` is valid Python and would silently answer the last item."""
        menu = (MenuItem(label="أ", question="س"),)
        assert question_for(menu, "m:-1") is None

    @pytest.mark.parametrize("data", ["", "x:0", "m:", "m:abc", "m:1.5", "0"])
    def test_junk_payloads_are_refused(self, data: str) -> None:
        """Anything that is not one of our buttons answers nothing."""
        assert question_for((MenuItem(label="أ", question="س"),), data) is None

    def test_an_empty_menu_refuses_every_tap(self) -> None:
        """The default tenant has no menu and must not answer index 0."""
        assert question_for((), "m:0") is None


class TestChannelRendering:
    """The same greeting, adapted to what the channel can display."""

    def test_telegram_gets_the_keyboard(self) -> None:
        config = BotConfig(
            welcome="أهلاً",
            menu=(MenuItem(label="المواعيد", question="ايه مواعيد العمل؟"),),
            short_description="s",
            description="d",
        )
        text, keyboard = render_greeting(config, channel="telegram", text=config.welcome)
        assert text == "أهلاً"
        assert keyboard is not None

    def test_whatsapp_gets_the_menu_as_text_and_no_keyboard(self) -> None:
        """Evolution has no inline keyboard, so the menu has to be readable.

        Turning it into a numbered list would invite a numeric reply, and this
        bot has no numeric routing — "1" would be answered as the literal
        string "1".
        """
        config = BotConfig(
            welcome="أهلاً",
            menu=(
                MenuItem(label="المواعيد", question="ايه مواعيد العمل؟"),
                MenuItem(label="الحجز", question="إزاي أحجز؟"),
            ),
            short_description="s",
            description="d",
        )
        text, keyboard = render_greeting(config, channel="evolution", text=config.welcome)
        assert keyboard is None
        assert text.startswith("أهلاً")
        assert "المواعيد" in text and "الحجز" in text
        assert "1." not in text

    def test_a_menu_less_tenant_gets_a_clean_message(self) -> None:
        """No menu means no empty heading trailing the greeting."""
        config = BotConfig(welcome="أهلاً", menu=(), short_description="s", description="d")
        text, keyboard = render_greeting(config, channel="evolution", text=config.welcome)
        assert text == "أهلاً"
        assert keyboard is None
        assert menu_as_text(()) == ""


class TestFormParsing:
    """The portal's parallel label/question fields."""

    def test_rows_pair_positionally(self) -> None:
        rows = parse_menu_rows(["المواعيد", "الحجز"], ["ايه المواعيد؟", "إزاي أحجز؟"])
        assert rows == [
            {"label": "المواعيد", "question": "ايه المواعيد؟"},
            {"label": "الحجز", "question": "إزاي أحجز؟"},
        ]

    def test_a_blank_label_drops_the_row(self) -> None:
        """A button nobody can read is not a service.

        A blank label with a question is what the form produces when an owner
        adds a row and only fills half of it.
        """
        rows = parse_menu_rows(["المواعيد", "  "], ["ايه المواعيد؟", "سؤال بلا زرار"])
        assert rows == [{"label": "المواعيد", "question": "ايه المواعيد؟"}]

    def test_a_missing_question_asks_the_label(self) -> None:
        """Browsers are not obliged to submit a blank field."""
        assert parse_menu_rows(["التوصيل"], []) == [
            {"label": "التوصيل", "question": "التوصيل"}
        ]

    def test_more_labels_than_questions_is_survived(self) -> None:
        """The two lists are separate form fields and can arrive unequal."""
        rows = parse_menu_rows(["أ", "ب", "ج"], ["سؤال أ"])
        assert [row["question"] for row in rows] == ["سؤال أ", "ب", "ج"]

    def test_the_cap_is_applied_before_storage(self) -> None:
        """Otherwise the extra rows are stored and silently never rendered."""
        rows = parse_menu_rows([f"ز{i}" for i in range(20)], [f"س{i}" for i in range(20)])
        assert len(rows) == MAX_MENU_ITEMS

    def test_whitespace_is_trimmed(self) -> None:
        rows = parse_menu_rows(["  المواعيد  "], ["  ايه المواعيد؟  "])
        assert rows == [{"label": "المواعيد", "question": "ايه المواعيد؟"}]
