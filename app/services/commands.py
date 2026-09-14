"""Bot commands — parsing, queueing, and what each one answers with.

Commands are deliberately *not* routed through the debounce buffer. Two
reasons:

* A command is a discrete intent, not a fragment of a thought. Tapping
  «المواعيد» and then «الحجز» should produce two answers; bundling them into one
  turn would ask the model a question nobody asked.
* ``/start`` was previously buffered like ordinary text, so the very first
  thing most visitors send cost a full model call — 6 to 40 seconds — to answer
  the literal string ``/start``.

The send still cannot happen in the webhook: ``CLAUDE.md`` rule 1 keeps the
request under 50ms, and a ``sendMessage`` is a few hundred milliseconds. So the
webhook enqueues and the worker sends, exactly as the debounce path does.
"""

import logging
import re

from app.core.arq import get_arq_pool
from app.services import bot_menu
from app.services.bot_menu import BotConfig

logger = logging.getLogger(__name__)

HANDLE_COMMAND_TASK = "handle_command"
HANDLE_MENU_TAP_TASK = "handle_menu_tap"

# ``/start`` alone, ``/start@velox_ai_bot0_bot`` as Telegram sends it in groups,
# and ``/start payload`` from a t.me deep link. Anything else is not a command.
_COMMAND_PATTERN = re.compile(r"^/([a-z0-9_]{1,32})(?:@[a-z0-9_]+)?$", re.IGNORECASE)

# Both show the welcome and the menu. They are kept distinct because they are
# distinct things to type, and both are what a customer reaches for.
MENU_COMMANDS = frozenset({"start", "menu"})
HELP_COMMANDS = frozenset({"help"})
KNOWN_COMMANDS = MENU_COMMANDS | HELP_COMMANDS


def parse_command(text: str) -> str | None:
    """Extract a bot command from a message, if that is what it is.

    Args:
        text: The raw message text.

    Returns:
        The lowercased command name without its slash or ``@botname`` suffix,
        or None when the message is not a command. Only the first token is
        considered, so a deep-link payload (``/start abc123``) still parses and
        a slash appearing mid-sentence does not.
    """
    stripped = text.strip()
    if not stripped:
        return None
    match = _COMMAND_PATTERN.match(stripped.split(maxsplit=1)[0])
    return match.group(1).lower() if match else None


def is_known_command(command: str) -> bool:
    """Whether the bot has a canned answer for this command.

    An unknown ``/foo`` is not a command as far as this bot is concerned — it
    falls through to the normal reply path, so a customer who types a slash
    gets an answer rather than silence.
    """
    return command in KNOWN_COMMANDS


def render_command(
    config: BotConfig, command: str, *, channel: str
) -> tuple[str, dict | None]:
    """Build the reply for a known command.

    Args:
        config: The tenant's presentation config.
        command: A command name from :func:`parse_command`.
        channel: Messaging channel the reply will be sent on.

    Returns:
        ``(text, reply_markup)``, ready for :func:`app.services.channels.send_reply`.
    """
    text = bot_menu.HELP_TEXT if command in HELP_COMMANDS else config.welcome
    return bot_menu.render_greeting(config, channel=channel, text=text)


async def enqueue_command(
    tenant_id: str, channel: str, peer: str, command: str
) -> None:
    """Queue a command for the worker to answer.

    Enqueued with no defer, unlike the debounce path: there is nothing to wait
    for, and a delay would only make the button feel broken.

    Args:
        tenant_id: Owning tenant, as a string UUID.
        channel: Messaging channel.
        peer: Channel-side user identifier.
        command: A command name from :func:`parse_command`.

    Raises:
        Exception: Propagates Redis/ARQ errors so the caller can decide how to
            degrade. Webhooks must still answer 200 — see ``app.api.webhooks``.
    """
    pool = await get_arq_pool()
    await pool.enqueue_job(HANDLE_COMMAND_TASK, tenant_id, channel, peer, command)
    logger.info(
        "command.queued tenant=%s channel=%s peer=%s command=%s",
        tenant_id,
        channel,
        peer,
        command,
    )


async def enqueue_menu_tap(
    tenant_id: str,
    channel: str,
    peer: str,
    callback_id: str,
    data: str,
) -> None:
    """Queue a menu button tap for the worker to answer.

    Args:
        tenant_id: Owning tenant, as a string UUID.
        channel: Messaging channel.
        peer: Channel-side user identifier — the chat, not the tapper.
        callback_id: Telegram's id for this callback, needed to stop the
            client's spinner.
        data: The raw ``callback_data`` string; resolved against the menu in
            the worker, where the tenant is loaded anyway.

    Raises:
        Exception: Propagates Redis/ARQ errors — see :func:`enqueue_command`.
    """
    pool = await get_arq_pool()
    await pool.enqueue_job(
        HANDLE_MENU_TAP_TASK, tenant_id, channel, peer, callback_id, data
    )
    logger.info(
        "menu.tap_queued tenant=%s channel=%s peer=%s data=%s",
        tenant_id,
        channel,
        peer,
        data,
    )
