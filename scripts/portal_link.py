"""Issue a customer's portal link.

The owner's access to the portal is a signed link — no password, no signup —
so handing one over is an operator action, and this is the tool for it::

    .venv/bin/python scripts/portal_link.py --tenant demo-clinic
    .venv/bin/python scripts/portal_link.py --tenant demo-clinic --rotate

``--rotate`` mints a fresh ``portal_salt``, which invalidates every link ever
issued for that tenant: that is how an owner is locked out, rather than
expiry, because the owner bookmarks the link.

Refuses to run while SECRET_KEY is the insecure placeholder or too short — a
link signed with a guessable key is full read access to the tenant's
knowledge and their customers' conversations, and a refusal here is cheaper
than a forged link there.
"""

import argparse
import asyncio
import os
import pathlib
import sys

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


def _parse_args() -> argparse.Namespace:
    """Read the command line."""
    parser = argparse.ArgumentParser(
        description="Issue (or rotate) a tenant's signed portal link.",
    )
    parser.add_argument(
        "--tenant",
        required=True,
        help="Tenant slug to issue a link for.",
    )
    parser.add_argument(
        "--base-url",
        default="http://localhost:8000",
        help="Where the app is reachable; the link is built against this.",
    )
    parser.add_argument(
        "--rotate",
        action="store_true",
        help="Mint a fresh portal_salt first, invalidating every link ever "
        "issued for this tenant. This is how an owner is locked out.",
    )
    return parser.parse_args()


async def main() -> int:
    args = _parse_args()

    from sqlalchemy import select

    from app.core.database import async_session_factory, init_db
    from app.models.tenant import Tenant
    from app.portal.tokens import (
        TokenError,
        ensure_portal_salt,
        issue_token,
    )

    await init_db()
    async with async_session_factory() as session:
        tenant = (
            await session.execute(select(Tenant).where(Tenant.slug == args.tenant))
        ).scalar_one_or_none()
        if tenant is None:
            print(f"no tenant with slug {args.tenant!r}")
            return 1

        if args.rotate:
            import secrets as _secrets

            tenant.portal_salt = _secrets.token_hex(16)
            await session.commit()
            print(f"rotated portal_salt — previous links for {args.tenant} are dead")

        salt = await ensure_portal_salt(session, tenant)

        try:
            token = issue_token(tenant.id, salt)
        except TokenError as exc:
            print(f"refusing to issue: {exc}")
            return 1

    base = args.base_url.rstrip("/")
    print(f"\n{base}/portal?token={token}\n")
    print(
        "Send this to the owner over a channel you trust. It is their entire "
        "authentication: no password, no signup. Rotate it with --rotate if "
        "it leaks."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))
