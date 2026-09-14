"""Publish a tenant's bot profile to Telegram: name, blurbs, commands, menu button.

A bot with no profile is a bot nobody can place. Before this ran, a visitor
landing on ``t.me/velox_ai_bot0_bot`` saw a bare chat: no description saying
what the business is, no blue «/» menu listing what it can do, and nothing that
distinguishes it from a hobby project. The copy for all of that already lives in
``tenant.settings["bot"]`` — this is what pushes it to Telegram.

Run deliberately, never on startup. The bot token is one identity shared by
everyone who has ever opened the link, and on this deployment it is also the bot
used for orchestration — a worker restart that silently rewrote its public name
and description would be an outward-facing change nobody asked for. So it is a
command someone runs and reads the output of.

    .venv/bin/python scripts/sync_bot_profile.py --show
    .venv/bin/python scripts/sync_bot_profile.py --tenant demo-restaurant
    .venv/bin/python scripts/sync_bot_profile.py --tenant demo-restaurant --dry-run
"""

import argparse
import asyncio
import os
import pathlib
import sys
from typing import Any

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

VENV_PY = PROJECT_ROOT / ".venv" / "bin" / "python"
if VENV_PY.exists() and pathlib.Path(sys.executable).resolve() != VENV_PY.resolve():
    try:
        import asyncpg  # noqa: F401
    except ImportError:
        os.execv(
            str(VENV_PY),
            [str(VENV_PY), str(pathlib.Path(__file__).resolve()), *sys.argv[1:]],
        )

# Telegram's own limits. Exceeding one is a 400 from the API, so the value is
# clipped here where it can be reported instead.
NAME_LIMIT = 64
SHORT_DESCRIPTION_LIMIT = 120
DESCRIPTION_LIMIT = 512

# What the blue «/» button lists. The bot answers all three (see
# ``app.services.commands``), so the menu is a description of what exists
# rather than an aspiration.
COMMANDS: list[dict[str, str]] = [
    {"command": "start", "description": "الترحيب وقايمة الخدمات"},
    {"command": "menu", "description": "قايمة الخدمات"},
    {"command": "help", "description": "إزاي تستخدمني"},
]


def _ok(message: str) -> None:
    print(f"[OK]   {message}")


def _warn(message: str) -> None:
    print(f"[WARN] {message}")


def _fail(message: str) -> None:
    print(f"[FAIL] {message}")


def _clip(value: str, limit: int, label: str) -> str:
    """Trim a value to Telegram's limit, saying so rather than being rejected."""
    if len(value) <= limit:
        return value
    _warn(f"{label} is {len(value)} chars; Telegram allows {limit} — trimming.")
    return value[:limit]


def _parse_args() -> argparse.Namespace:
    """Read the command line."""
    parser = argparse.ArgumentParser(
        description="Push a tenant's bot copy to the Telegram profile.",
    )
    parser.add_argument(
        "--tenant",
        default="",
        help="Tenant slug. Defaults to TELEGRAM_TENANT_SLUG — the tenant this "
        "deployment's bot actually answers for.",
    )
    parser.add_argument(
        "--show",
        action="store_true",
        help="Read the profile back from Telegram and print it, changing "
        "nothing. This is how you confirm a previous run landed.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Print what would be sent without calling Telegram.",
    )
    return parser.parse_args()


async def _call(
    client: Any, token: str, method: str, payload: dict | None = None
) -> tuple[bool, Any]:
    """Call one Bot API method, returning ``(ok, result_or_error)``."""
    url = f"https://api.telegram.org/bot{token}/{method}"
    try:
        response = await client.post(url, json=payload or {})
    except Exception as exc:  # noqa: BLE001 — transport errors are reported, not raised
        return False, f"transport error: {type(exc).__name__}: {exc}"

    try:
        body = response.json()
    except ValueError:
        return False, f"HTTP {response.status_code}: {response.text[:200]}"

    if not body.get("ok"):
        # Telegram's description is the whole diagnosis — "chat not found",
        # "not enough rights" — so it is passed through rather than summarized.
        return False, f"HTTP {response.status_code}: {body.get('description')}"
    return True, body.get("result")


async def _show(client: Any, token: str) -> int:
    """Print the profile Telegram currently holds."""
    failures = 0
    for method, key in (
        ("getMyName", "name"),
        ("getMyShortDescription", "short_description"),
        ("getMyDescription", "description"),
    ):
        ok, result = await _call(client, token, method)
        if not ok:
            _fail(f"{method}: {result}")
            failures += 1
            continue
        _ok(f"{key}: {result.get(key) or '(empty)'}")

    ok, result = await _call(client, token, "getMyCommands")
    if ok:
        listed = ", ".join(c["command"] for c in result) or "(none)"
        _ok(f"commands: {listed}")
    else:
        _fail(f"getMyCommands: {result}")
        failures += 1

    ok, result = await _call(client, token, "getChatMenuButton")
    if ok:
        _ok(f"menu button: {result.get('type')}")
    else:
        _fail(f"getChatMenuButton: {result}")
        failures += 1

    return 1 if failures else 0


async def _sync(client: Any, token: str, tenant: Any, *, dry_run: bool) -> int:
    """Push the tenant's copy to Telegram.

    Returns:
        A process exit code: 0 when every call succeeded.
    """
    from app.services.bot_menu import load_bot_config

    config = load_bot_config(tenant)
    name = _clip(tenant.name, NAME_LIMIT, "name")
    short = _clip(config.short_description, SHORT_DESCRIPTION_LIMIT, "short description")
    description = _clip(config.description, DESCRIPTION_LIMIT, "description")

    # setChatMenuButton with type "commands" is what turns the button beside
    # the message box into the list registered by setMyCommands. Without it a
    # client that has not cached the commands shows a generic icon instead.
    calls: list[tuple[str, dict]] = [
        ("setMyName", {"name": name}),
        ("setMyShortDescription", {"short_description": short, "language_code": "ar"}),
        ("setMyDescription", {"description": description, "language_code": "ar"}),
        ("setMyCommands", {"commands": COMMANDS, "language_code": "ar"}),
        ("setChatMenuButton", {"menu_button": {"type": "commands"}}),
    ]

    if dry_run:
        print(f"--- would publish for {tenant.slug} ---")
        print(f"name:              {name}")
        print(f"short description: {short}")
        print(f"description:       {description}")
        print(f"commands:          {', '.join(c['command'] for c in COMMANDS)}")
        print("menu button:       commands")
        return 0

    failures = 0
    for method, payload in calls:
        ok, result = await _call(client, token, method, payload)
        if ok:
            _ok(f"{method}: {result if result is not None else 'done'}")
        else:
            _fail(f"{method}: {result}")
            failures += 1

    if failures:
        _fail(f"{failures} of {len(calls)} calls failed — the profile is partly updated.")
        return 1

    _ok(f"profile published for {tenant.slug}")
    return 0


async def main() -> int:
    """Entry point."""
    args = _parse_args()

    import httpx
    from sqlalchemy import select

    from app.core.config import settings
    from app.core.database import async_session_factory, init_db
    from app.models.tenant import Tenant

    token = settings.telegram_bot_token
    if not token:
        _fail("TELEGRAM_BOT_TOKEN is not set — nothing to publish to.")
        return 2

    slug = args.tenant or settings.telegram_tenant_slug.strip()
    if not slug:
        _fail(
            "No tenant given and TELEGRAM_TENANT_SLUG is empty. Pass --tenant, "
            "because publishing the default tenant's copy would describe this "
            "bot as a workspace nobody owns."
        )
        return 2

    # Registers every model on Base.metadata. Without it the mapper cannot
    # resolve Tenant's string relationships and the select below fails.
    await init_db()
    async with async_session_factory() as session:
        result = await session.execute(select(Tenant).where(Tenant.slug == slug))
        tenant = result.scalar_one_or_none()

    if tenant is None:
        _fail(f"No tenant with slug {slug!r}.")
        return 2
    if not tenant.is_active:
        _warn(f"Tenant {slug!r} is deactivated; this is probably not intended.")

    async with httpx.AsyncClient(timeout=30) as client:
        if args.show:
            return await _show(client, token)
        return await _sync(client, token, tenant, dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
