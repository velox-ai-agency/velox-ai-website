"""The bot's presentation layer: its greeting, its services menu, its profile.

A bot that only answers questions presents nothing. A visitor arriving from a
t.me link lands in an empty chat with no idea what the business is or what they
can ask, and the first thing most of them send is ``/start`` — which, before
this module existed, was buffered as ordinary text and answered by the model at
the cost of a full model call.

The content lives in ``tenant.settings["bot"]`` so it needs no migration and no
new table. It is namespaced under a single key because two other settings are
already read from that column: ``system_prompt`` in ``app.services.prompts``
and ``models`` in ``app.services.replies``.

Everything here parses defensively. A malformed menu must not take a live demo
dark, so an unusable entry is skipped and logged rather than raising, and a
tenant with no ``bot`` config at all still gets a greeting that names the
business.
"""

import logging
from collections.abc import Sequence
from dataclasses import dataclass

from app.models.tenant import Tenant

logger = logging.getLogger(__name__)

# Telegram caps callback_data at 64 bytes, so a button carries its item's
# position rather than its label — an Arabic label alone can exceed the cap.
CALLBACK_PREFIX = "m:"

# Two per row: a phone shows two full-width buttons comfortably, and Telegram
# wraps longer rows unpredictably on narrow screens.
_BUTTONS_PER_ROW = 2

# A menu is a short list of the things customers actually ask about. Past this
# it stops being scannable and becomes a wall of buttons, so the surplus is
# dropped with a warning naming how much. The portal states the limit next to
# the editor.
MAX_MENU_ITEMS = 8

# Sent for /help. A constant rather than per-tenant copy: the welcome is the
# tenant's voice, this is a description of the mechanism, which is ours.
HELP_TEXT = (
    "اكتب سؤالك عادي وأنا هجاوبك من معلومات المحل.\n"
    "أو دوس على أي زرار تحت تختار الموضوع اللي يهمك."
)


@dataclass(frozen=True)
class MenuItem:
    """One tappable service in the bot's menu.

    Attributes:
        label: Text on the button — what the customer reads.
        question: What is actually asked when it is tapped. Kept separate
            because a button reads better as a short noun phrase («المنيو
            والأسعار») while retrieval matches a real sentence («ايه المنيو
            والأسعار عندكم؟»).
    """

    label: str
    question: str


@dataclass(frozen=True)
class BotConfig:
    """Everything a tenant has said about how its bot presents itself.

    Every field is usable as-is: parsing supplies a default derived from the
    tenant's name rather than leaving a gap for a caller to fill in.

    Attributes:
        welcome: Sent on /start and /menu.
        menu: The services menu, possibly empty.
        short_description: Telegram profile blurb, shown in the chat list.
        description: Telegram profile text, shown on the empty chat screen —
            what a visitor reads before they have sent anything.
    """

    welcome: str
    menu: tuple[MenuItem, ...]
    short_description: str
    description: str


def _clean(value: object) -> str:
    """Return a stripped string, or empty for anything that is not a string.

    Args:
        value: Raw value from the tenant's JSON settings.

    Returns:
        The stripped string, or an empty string.
    """
    return value.strip() if isinstance(value, str) else ""


def default_welcome(tenant: Tenant) -> str:
    """Build the greeting used when the owner has not written one.

    Names the business, because a bot that opens with a generic "how can I
    help?" is indistinguishable from every other bot.

    Args:
        tenant: The tenant the bot answers for.

    Returns:
        The greeting.
    """
    return f"أهلاً بيك في {tenant.name} 👋\nاسألني أي حاجة عن خدماتنا وأنا هجاوبك."


def default_short_description(tenant: Tenant) -> str:
    """Build the Telegram short description used when none is configured."""
    return f"مساعد {tenant.name}"


def default_description(tenant: Tenant) -> str:
    """Build the Telegram profile description used when none is configured."""
    return f"اسألني أي حاجة عن {tenant.name} وأنا هجاوبك من معلوماتنا."


def _parse_menu(raw: object) -> tuple[MenuItem, ...]:
    """Parse the configured menu, dropping anything unusable.

    Args:
        raw: The ``menu`` value from the tenant's ``bot`` settings.

    Returns:
        The usable items, in configured order, at most ``MAX_MENU_ITEMS``.
    """
    if not isinstance(raw, list):
        return ()

    items: list[MenuItem] = []
    for entry in raw:
        if isinstance(entry, str):
            # Shorthand for a hand-written settings blob: the label doubles as
            # the question.
            label = question = entry.strip()
        elif isinstance(entry, dict):
            label = _clean(entry.get("label"))
            # A label with no question is still usable — asking for the label
            # verbatim retrieves on the same words the customer just read.
            question = _clean(entry.get("question")) or label
        else:
            logger.warning(
                "bot_menu.skipped_entry reason=not_a_string_or_object type=%s",
                type(entry).__name__,
            )
            continue

        if not label:
            logger.warning("bot_menu.skipped_entry reason=no_label")
            continue
        items.append(MenuItem(label=label, question=question))

    if len(items) > MAX_MENU_ITEMS:
        logger.warning(
            "bot_menu.truncated kept=%d dropped=%d",
            MAX_MENU_ITEMS,
            len(items) - MAX_MENU_ITEMS,
        )
        items = items[:MAX_MENU_ITEMS]
    return tuple(items)


def load_bot_config(tenant: Tenant) -> BotConfig:
    """Read a tenant's presentation config, never raising.

    Args:
        tenant: The tenant to read. Any missing or wrongly-typed field falls
            back to a default rather than propagating an error into the reply
            path.

    Returns:
        The configuration, ready to render.
    """
    raw = tenant.settings if isinstance(tenant.settings, dict) else {}
    bot = raw.get("bot")
    if not isinstance(bot, dict):
        if bot is not None:
            logger.warning(
                "bot_menu.malformed_config tenant=%s type=%s — using defaults",
                tenant.slug,
                type(bot).__name__,
            )
        bot = {}

    return BotConfig(
        welcome=_clean(bot.get("welcome")) or default_welcome(tenant),
        menu=_parse_menu(bot.get("menu")),
        short_description=(
            _clean(bot.get("short_description")) or default_short_description(tenant)
        ),
        description=_clean(bot.get("description")) or default_description(tenant),
    )


def callback_data(index: int) -> str:
    """Encode a menu position as Telegram callback data."""
    return f"{CALLBACK_PREFIX}{index}"


def question_for(menu: Sequence[MenuItem], data: str) -> str | None:
    """Resolve a tapped button back to the question it stands for.

    Args:
        menu: The menu as it is configured *now*, which is not necessarily the
            menu that was on screen when the button was tapped.
        data: The ``callback_data`` string from the callback query.

    Returns:
        The question to ask, or None when the tap cannot be honoured — an
        unparseable payload, or a position the current menu does not have.
    """
    if not data.startswith(CALLBACK_PREFIX):
        return None
    try:
        index = int(data[len(CALLBACK_PREFIX) :])
    except ValueError:
        return None

    if index < 0 or index >= len(menu):
        # The menu was edited between the keyboard being sent and the button
        # being tapped. Sending the item now at that position would ask a
        # question the customer never chose, so this is refused and said out
        # loud instead.
        logger.info(
            "bot_menu.stale_tap index=%d menu_size=%d", index, len(menu)
        )
        return None
    return menu[index].question


def telegram_keyboard(menu: Sequence[MenuItem]) -> dict | None:
    """Render the menu as a Telegram inline keyboard.

    Args:
        menu: The items to render.

    Returns:
        A ``reply_markup`` object, or None when there is nothing to show.
    """
    if not menu:
        return None
    buttons = [
        {"text": item.label, "callback_data": callback_data(index)}
        for index, item in enumerate(menu)
    ]
    rows = [
        buttons[start : start + _BUTTONS_PER_ROW]
        for start in range(0, len(buttons), _BUTTONS_PER_ROW)
    ]
    return {"inline_keyboard": rows}


def menu_as_text(menu: Sequence[MenuItem]) -> str:
    """Render the menu as text, for channels with no tappable keyboard.

    Deliberately not numbered: a numbered list invites a numeric reply, and
    this bot has no numeric routing — a customer typing "1" would get a model
    answer to the literal string "1".

    Args:
        menu: The items to render.

    Returns:
        The menu as a bulleted block, or an empty string when there is none.
    """
    if not menu:
        return ""
    lines = "\n".join(f"• {item.label}" for item in menu)
    return f"\n\nأقدر أساعدك في:\n{lines}\n\nاكتب سؤالك وأنا هجاوبك."


def render_greeting(
    config: BotConfig, *, channel: str, text: str
) -> tuple[str, dict | None]:
    """Adapt a greeting to what the channel can actually display.

    Args:
        config: The tenant's presentation config.
        channel: Messaging channel the greeting will be sent on.
        text: The greeting body (the welcome, or the help text).

    Returns:
        ``(text, reply_markup)``. ``reply_markup`` is Telegram-only and None
        when the tenant has no menu.
    """
    if channel == "telegram":
        return text, telegram_keyboard(config.menu)
    # Other channels get the same menu as text. Evolution's interactive list is
    # a different API surface, and until its payload is confirmed against the
    # running instance a plain list is the honest rendering: it shows what the
    # bot can answer without implying a tap path that is not there.
    return text + menu_as_text(config.menu), None


def parse_menu_rows(
    labels: Sequence[str], questions: Sequence[str]
) -> list[dict[str, str]]:
    """Build menu entries from the portal's parallel form fields.

    Args:
        labels: Submitted button labels, in row order.
        questions: Submitted questions, positionally matching ``labels``. A
            short or missing list is tolerated rather than raising — the
            browser is not obliged to submit a blank row.

    Returns:
        Menu entries ready to be stored as JSON, capped at ``MAX_MENU_ITEMS``.
        Rows with no label are dropped, because a button nobody can read is
        not a service.
    """
    rows: list[dict[str, str]] = []
    for index, label in enumerate(labels):
        cleaned_label = _clean(label)
        if not cleaned_label:
            continue
        question = _clean(questions[index]) if index < len(questions) else ""
        rows.append(
            {"label": cleaned_label, "question": question or cleaned_label}
        )
        if len(rows) == MAX_MENU_ITEMS:
            break
    return rows
