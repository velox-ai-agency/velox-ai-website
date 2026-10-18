"""Point a real Telegram bot at this app, end to end.

Every reply the pipeline has produced so far went to a stub, and the WhatsApp
path 404s because no Evolution instance exists — so nothing has ever been
delivered to a person. Telegram needs no QR code and no WhatsApp number, and
the outbound path (``channels._send_telegram``) is already implemented, so it is
the shortest route to a real conversation with a real model.

Three things have to be true at once, and this checks all three:

1. **The token is valid.** A bot token from @BotFather. Put it in ``.env`` as
   ``TELEGRAM_BOT_TOKEN`` — not in a chat, and not on a command line, where it
   would land in shell history.
2. **The app is listening**, because Telegram delivers updates by POST. This
   checks the local port before registering anything.
3. **Telegram can reach it over HTTPS.** Telegram refuses plain HTTP, so a local
   run needs a tunnel. ``--tunnel`` starts one and registers it for you.

Telegram is the right tool for a local test and the wrong one for production:
a quick tunnel's URL changes every run, and Telegram drops the webhook when it
fails repeatedly.

    .venv/bin/python scripts/setup_telegram.py --check
    .venv/bin/python scripts/setup_telegram.py --generate-secret
    .venv/bin/python scripts/setup_telegram.py --tunnel      # blocks; Ctrl-C to stop
    .venv/bin/python scripts/setup_telegram.py --info
    .venv/bin/python scripts/setup_telegram.py --delete
"""

import argparse
import asyncio
import os
import pathlib
import re
import secrets
import signal
import sys

PROJECT_ROOT = pathlib.Path(__file__).resolve().parent.parent
VENV_PY = PROJECT_ROOT / ".venv" / "bin" / "python"
if VENV_PY.exists() and pathlib.Path(sys.executable).resolve() != VENV_PY.resolve():
    try:
        import asyncpg  # noqa: F401
    except ImportError:
        os.execv(
            str(VENV_PY),
            [str(VENV_PY), str(pathlib.Path(__file__).resolve()), *sys.argv[1:]],
        )

ENV_PATH = PROJECT_ROOT / ".env"
WEBHOOK_PATH = "/webhook/telegram"
# trycloudflare prints this once the tunnel is up. Quick tunnels are ephemeral:
# the hostname is different every run, so the webhook must be re-registered.
TUNNEL_URL = re.compile(r"https://[a-z0-9][a-z0-9-]*\.trycloudflare\.com")


def _ok(message: str) -> None:
    print(f"[OK]   {message}")


def _fail(message: str) -> None:
    print(f"[FAIL] {message}")


def _warn(message: str) -> None:
    print(f"[WARN] {message}")


def set_env_var(key: str, value: str) -> bool:
    """Write ``key=value`` into ``.env``, replacing any existing line.

    The value is never printed. A secret that scrolls past in a terminal has
    leaked just as surely as one pasted into a chat.

    Args:
        key: Variable name.
        value: Its new value.

    Returns:
        True if the file was rewritten.
    """
    if not ENV_PATH.exists():
        return False
    lines = ENV_PATH.read_text().splitlines()
    prefix = f"{key}="
    replaced = False
    for index, line in enumerate(lines):
        if line.startswith(prefix):
            lines[index] = f"{key}={value}"
            replaced = True
            break
    if not replaced:
        lines.append(f"{key}={value}")
    # Written through a temporary file so an interrupted run cannot truncate a
    # file that holds every other credential in the project.
    temporary = ENV_PATH.with_suffix(".env.tmp")
    temporary.write_text("\n".join(lines) + "\n")
    temporary.chmod(0o600)
    temporary.replace(ENV_PATH)
    return True


async def call(method: str, *, token: str, payload: dict | None = None) -> dict:
    """Call one Telegram Bot API method.

    Args:
        method: Bot API method name.
        token: Bot token.
        payload: JSON body, if the method takes one.

    Returns:
        The parsed response.

    Raises:
        RuntimeError: If Telegram reported a failure or was unreachable.
    """
    import httpx

    url = f"https://api.telegram.org/bot{token}/{method}"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            response = (
                await client.post(url, json=payload or {})
                if payload is not None
                else await client.get(url)
            )
    except httpx.HTTPError as exc:
        raise RuntimeError(f"could not reach the Telegram API: {exc}") from exc
    try:
        body = response.json()
    except ValueError as exc:
        raise RuntimeError(f"Telegram returned {response.status_code}, not JSON") from exc
    if not body.get("ok"):
        raise RuntimeError(f"{body.get('error_code')}: {body.get('description')}")
    return body.get("result") or {}


def _local_reachable(port: int) -> bool:
    """Whether something is listening on the local port.

    Registered before this is true, a webhook points at nothing: Telegram
    accepts the URL, then every delivery fails, and the only evidence is in
    ``getWebhookInfo``.
    """
    import socket

    with socket.socket() as probe:
        probe.settimeout(0.5)
        return probe.connect_ex(("127.0.0.1", port)) == 0


async def _check(token: str, port: int) -> bool:
    """Validate the token, report the bot, and check the app is listening."""
    healthy = True
    try:
        me = await call("getMe", token=token)
        _ok(f"token is valid: @{me.get('username')} ({me.get('first_name')})")
        print(f"       open https://t.me/{me.get('username')} and send it a message")
        print(f"       can_join_groups={me.get('can_join_groups')}")
    except RuntimeError as exc:
        _fail(f"token rejected: {exc}")
        healthy = False

    if _local_reachable(port):
        _ok(f"something is listening on 127.0.0.1:{port}")
    else:
        _fail(
            f"nothing is listening on 127.0.0.1:{port} — start the app first:\n"
            f"       .venv/bin/uvicorn app.main:app --port {port}"
        )
        healthy = False

    from app.core.config import settings

    if settings.telegram_webhook_secret:
        _ok("TELEGRAM_WEBHOOK_SECRET is set; the endpoint will reject other callers")
    else:
        _warn(
            "TELEGRAM_WEBHOOK_SECRET is not set, so anyone who learns the webhook "
            "URL can inject messages. Run --generate-secret to fix that."
        )
    return healthy


async def _register(token: str, public_url: str, secret: str | None) -> bool:
    """Point Telegram at this app's webhook and confirm Telegram agrees."""
    payload: dict = {
        "url": f"{public_url.rstrip('/')}{WEBHOOK_PATH}",
        # Only messages: the app extracts text messages, and subscribing to
        # everything else just delivers updates it will discard.
        "allowed_updates": ["message"],
        "drop_pending_updates": True,
    }
    if secret:
        # Telegram echoes this back in X-Telegram-Bot-Api-Secret-Token, which is
        # the header the webhook handler checks.
        payload["secret_token"] = secret
    try:
        await call("setWebhook", token=token, payload=payload)
    except RuntimeError as exc:
        _fail(f"setWebhook rejected: {exc}")
        return False

    info = await call("getWebhookInfo", token=token)
    _ok(f"webhook registered: {info.get('url')}")
    if info.get("last_error_message"):
        _warn(
            f"Telegram reports a previous delivery failure: "
            f"{info['last_error_message']}"
        )
    print(f"       pending updates: {info.get('pending_update_count', 0)}")
    return True


async def _tunnel(token: str, port: int, secret: str | None) -> int:
    """Run a quick tunnel and register it, until interrupted.

    Blocks on purpose: the webhook is only useful while the tunnel is alive, so
    exiting here would leave Telegram posting into a dead URL.
    """
    import subprocess

    if not _local_reachable(port):
        _fail(
            f"nothing is listening on 127.0.0.1:{port}; start the app and the "
            f"worker before the tunnel"
        )
        return 1

    process = subprocess.Popen(
        ["cloudflared", "tunnel", "--url", f"http://localhost:{port}"],
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )
    print("starting a quick tunnel (this takes a few seconds)...")
    public_url = ""
    assert process.stdout is not None
    for line in process.stdout:
        if process.poll() is not None:
            break
        match = TUNNEL_URL.search(line)
        if match:
            public_url = match.group(0)
            break

    if not public_url:
        process.terminate()
        _fail("cloudflared did not report a tunnel URL")
        return 1

    _ok(f"tunnel is up: {public_url}")
    if not await _register(token, public_url, secret):
        process.terminate()
        return 1

    print(
        "\nSend your bot a message now. The reply is produced by the real model "
        "chain,\nso expect tens of seconds — that is the latency under test.\n"
        "Ctrl-C to stop and remove the webhook."
    )
    try:
        await asyncio.Event().wait()
    except (KeyboardInterrupt, asyncio.CancelledError):
        pass
    finally:
        process.send_signal(signal.SIGTERM)
        try:
            await call("deleteWebhook", token=token)
            _ok("webhook removed")
        except RuntimeError as exc:
            _warn(f"could not remove the webhook: {exc}")
    return 0


async def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Validate token and port")
    parser.add_argument("--tunnel", action="store_true", help="Tunnel and register")
    parser.add_argument("--url", help="Public base URL to register instead")
    parser.add_argument("--info", action="store_true", help="Show the current webhook")
    parser.add_argument("--delete", action="store_true", help="Remove the webhook")
    parser.add_argument(
        "--generate-secret",
        action="store_true",
        help="Write a random TELEGRAM_WEBHOOK_SECRET into .env (never printed)",
    )
    parser.add_argument(
        "--set-token",
        action="store_true",
        help="Prompt for the bot token and write it into .env without echoing it",
    )
    parser.add_argument("--port", type=int, default=8000, help="Local app port")
    args = parser.parse_args()

    if args.set_token:
        # getpass so the token is not echoed, and written straight into .env so
        # it reaches neither the shell history nor a chat transcript. A leaked
        # bot token lets anyone read every message the bot receives.
        import getpass

        if not sys.stdin.isatty():
            # Without a terminal getpass falls back to echoing the input, which
            # defeats the point, and raises EOFError when there is no input at
            # all. Better to say so than to print a traceback.
            _fail(
                "no terminal available, so the token cannot be hidden.\n"
                "       Run this in your own shell, or add the line to .env by "
                "hand:\n"
                "       TELEGRAM_BOT_TOKEN=<token>"
            )
            return 1
        try:
            value = getpass.getpass("Bot token (input hidden): ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            _fail("cancelled")
            return 1
        if not value:
            _fail("nothing entered")
            return 1
        if not re.fullmatch(r"\d+:[A-Za-z0-9_-]{30,}", value):
            _warn("that does not look like a bot token (<digits>:<chars>); using it anyway")
        if not set_env_var("TELEGRAM_BOT_TOKEN", value):
            _fail(".env not found; create it with scripts/setup_env.py first")
            return 1
        _ok("TELEGRAM_BOT_TOKEN written to .env (value not shown)")
        print("       now run --check to verify it")
        return 0

    if args.generate_secret:
        value = secrets.token_urlsafe(32)
        if not set_env_var("TELEGRAM_WEBHOOK_SECRET", value):
            _fail(".env not found; create it with scripts/setup_env.py first")
            return 1
        _ok("TELEGRAM_WEBHOOK_SECRET written to .env (value not shown)")
        print("       restart the app so it picks the secret up")
        return 0

    from app.core.config import settings

    token = settings.telegram_bot_token
    if not token:
        _fail(
            "TELEGRAM_BOT_TOKEN is not set.\n"
            "       1. message @BotFather on Telegram and send /newbot\n"
            "       2. put the token in .env as TELEGRAM_BOT_TOKEN=<token>\n"
            "       Add it to the file directly — a token pasted into a chat is "
            "compromised."
        )
        return 1

    if args.info:
        info = await call("getWebhookInfo", token=token)
        _ok(f"url: {info.get('url') or '(none registered)'}")
        print(f"       pending updates: {info.get('pending_update_count', 0)}")
        if info.get("last_error_message"):
            _warn(f"last delivery failed: {info['last_error_message']}")
        return 0

    if args.delete:
        await call("deleteWebhook", token=token, payload={"drop_pending_updates": True})
        _ok("webhook removed")
        return 0

    if args.url:
        return 0 if await _register(token, args.url, settings.telegram_webhook_secret) else 1

    if args.tunnel:
        return await _tunnel(token, args.port, settings.telegram_webhook_secret)

    return 0 if await _check(token, args.port) else 1


if __name__ == "__main__":
    try:
        raise SystemExit(asyncio.run(main()))
    except KeyboardInterrupt:
        print()
