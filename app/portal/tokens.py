"""Portal link tokens: HMAC-signed, per-tenant, revocable.

The owner reaches the portal through a link we issue — no passwords, no
signup, no sessions. The token is the entire authentication, so it is
designed around what that implies:

- **The signature key is domain-separated** from ``secret_key`` via a fixed
  label, so a leaked portal key is not a leaked application key (and vice
  versa).
- **Revocation, not expiry, is the primary control.** The signature also
  covers a per-tenant ``portal_salt``; rotating that salt invalidates every
  link ever issued for the tenant without touching anyone else's. The default
  TTL is "never", because the owner will bookmark the link and a bookmark that
  dies is a support ticket.
- **The insecure default secret is a hard failure.** ``secret_key`` ships as
  a placeholder; a portal signing with it is forgeable, and a forged token is
  full read access to a tenant's knowledge and their customers'
  conversations. Issuing refuses rather than silently producing a link anyone
  can mint.
"""

import base64
import hashlib
import hmac
import logging
import secrets
from datetime import datetime, timedelta, timezone
from uuid import UUID

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models.tenant import Tenant

logger = logging.getLogger(__name__)

# The domain-separation label. Bumped (v2, v3…) only to invalidate every
# issued link at once — a key rollover, not something to change casually.
KEY_LABEL = b"velox-portal-v1"

INSECURE_DEFAULT_SECRET = "change-this-to-a-secure-random-string"


class TokenError(Exception):
    """A portal token was rejected. The reason is never shown to the caller."""


def portal_secret(secret_key: str) -> bytes:
    """Derive the portal signing key from the application secret.

    Args:
        secret_key: The configured application secret.

    Returns:
        HMAC-SHA256 of the domain label under the application secret.
    """
    return hmac.new(secret_key.encode("utf-8"), KEY_LABEL, hashlib.sha256).digest()


def _sign(secret: bytes, payload: str) -> str:
    return hmac.new(secret, payload.encode("utf-8"), hashlib.sha256).hexdigest()


def _b64encode(value: str) -> str:
    return base64.urlsafe_b64encode(value.encode("utf-8")).decode("ascii").rstrip("=")


def _b64decode(value: str) -> str:
    # Restore the padding b64encode stripped.
    padded = value + "=" * (-len(value) % 4)
    try:
        return base64.urlsafe_b64decode(padded.encode("ascii")).decode("utf-8")
    except (ValueError, UnicodeDecodeError) as exc:
        raise TokenError("malformed token") from exc


def issue_token(
    tenant_id: UUID, portal_salt: str, *, secret_key: str | None = None
) -> str:
    """Mint a portal link token for a tenant.

    Args:
        tenant_id: The tenant the link belongs to.
        portal_salt: The tenant's revocation salt, read while the tenant row is
            live — the same lesson the demo-cases crash taught: an expired ORM
            attribute re-loaded from async code raises MissingGreenlet.
        secret_key: Overrides the configured secret (used by tests). The
            configured one is read lazily so a test that patches ``settings``
            sees the patched value.

    Returns:
        The token to append to the portal URL.

    Raises:
        TokenError: If the configured secret is still the insecure placeholder,
            or would be trivially guessable. Refusing here is what stops a
            forgeable link from ever being handed to a customer.
    """
    key = settings.secret_key if secret_key is None else secret_key
    if key == INSECURE_DEFAULT_SECRET or len(key) < 32:
        raise TokenError(
            "refusing to issue a portal link: SECRET_KEY is the insecure "
            "default or too short. Set a real SECRET_KEY (>= 32 characters) "
            "in .env first."
        )

    expires = ""
    if settings.portal_link_ttl_days > 0:
        expires = str(
            int(
                (
                    datetime.now(timezone.utc)
                    + timedelta(days=settings.portal_link_ttl_days)
                ).timestamp()
            )
        )
    payload = f"{tenant_id}.{portal_salt}.{expires}"
    return f"{_b64encode(payload)}.{_sign(portal_secret(key), payload)}"


def verify_token(token: str, *, secret_key: str | None = None) -> tuple[UUID, str]:
    """Check a portal token's signature and shape.

    Every rejection raises the same exception with a deliberately unhelpful
    message: the endpoint renders one "this link is not valid" page for all of
    them, and a distinguishing message would let an attacker learn whether a
    tenant exists.

    Args:
        token: The token from the URL.
        secret_key: Overrides the configured secret (used by tests).

    Returns:
        ``(tenant_id, portal_salt)`` — the salt is returned so the caller can
        compare it against the tenant's *current* salt, which is the actual
        revocation check. A token signed under an old salt verifies here and
        is rejected by that comparison.

    Raises:
        TokenError: If the token is malformed, the signature does not match, or
            it has expired.
    """
    key = settings.secret_key if secret_key is None else secret_key
    parts = token.split(".")
    if len(parts) != 2:
        raise TokenError("invalid token")

    payload_b64, signature = parts
    payload = _b64decode(payload_b64)

    # compare_digest on the hex digest, per the same reasoning as
    # app.api.webhooks._secret_ok. It refuses non-ASCII str, and a token is
    # attacker-supplied bytes decoded with arbitrary content, so it runs on
    # UTF-8 encodings of both sides — a TypeError here would be a 500, and a
    # forged link must never earn better than the rejection page.
    expected = _sign(portal_secret(key), payload)
    try:
        if not secrets.compare_digest(
            signature.encode("utf-8"), expected.encode("utf-8")
        ):
            raise TokenError("invalid token")
    except UnicodeEncodeError as exc:
        raise TokenError("invalid token") from exc

    fields = payload.split(".")
    if len(fields) != 3:
        raise TokenError("invalid token")
    tenant_raw, salt, expires_raw = fields
    try:
        tenant_id = UUID(tenant_raw)
    except ValueError as exc:
        raise TokenError("invalid token") from exc

    if expires_raw:
        try:
            expires_at = datetime.fromtimestamp(int(expires_raw), tz=timezone.utc)
        except (ValueError, OverflowError) as exc:
            raise TokenError("invalid token") from exc
        if datetime.now(timezone.utc) >= expires_at:
            raise TokenError("invalid token")

    return tenant_id, salt


async def ensure_portal_salt(session: AsyncSession, tenant: Tenant) -> str:
    """Read the tenant's portal salt, minting one on first use.

    Args:
        session: Open database session.
        tenant: The tenant, with its attributes live.

    Returns:
        The tenant's portal salt. Persisted when it was empty, so the first
        link issued for a tenant and every later one cover the same value.
    """
    # Read while live, before anything below can expire the instance.
    salt = tenant.portal_salt
    if salt:
        return salt
    salt = secrets.token_hex(16)
    tenant.portal_salt = salt
    await session.commit()
    return salt
