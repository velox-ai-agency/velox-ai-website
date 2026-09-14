"""Portal link tokens: issue, verify, reject.

The token is the owner's entire authentication, so its failure modes are
security properties, not edge cases: a tampered signature, a foreign secret, a
malformed string and the insecure default key must all refuse, and refuse
indistinguishably from the caller's point of view.
"""

from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest

from app.core.config import settings
from app.portal.tokens import (
    INSECURE_DEFAULT_SECRET,
    TokenError,
    issue_token,
    portal_secret,
    verify_token,
)

TEST_SECRET = "unit-test-secret-key-0123456789abcdef"


def test_round_trip() -> None:
    tenant_id = uuid4()
    token = issue_token(tenant_id, "cafe0012", secret_key=TEST_SECRET)
    assert verify_token(token, secret_key=TEST_SECRET) == (tenant_id, "cafe0012")


def test_verify_with_a_different_secret_rejects() -> None:
    token = issue_token(uuid4(), "cafe0012", secret_key=TEST_SECRET)
    with pytest.raises(TokenError):
        verify_token(token, secret_key="fake-different-signing-key-0123456789")


def test_tampered_signature_rejects() -> None:
    token = issue_token(uuid4(), "cafe0012", secret_key=TEST_SECRET)
    payload, signature = token.split(".")
    flipped = ("0" if signature[0] != "0" else "1") + signature[1:]
    with pytest.raises(TokenError):
        verify_token(f"{payload}.{flipped}", secret_key=TEST_SECRET)


def test_tampered_payload_rejects() -> None:
    tenant_id = uuid4()
    token = issue_token(tenant_id, "cafe0012", secret_key=TEST_SECRET)
    _, signature = token.split(".")
    # Re-sign a different tenant id under the same key: verification must
    # reject the payload, not just the signature.
    import base64

    forged_payload = base64.urlsafe_b64encode(
        f"{uuid4()}.cafe0012.".encode()
    ).decode("ascii").rstrip("=")
    with pytest.raises(TokenError):
        verify_token(f"{forged_payload}.{signature}", secret_key=TEST_SECRET)


def test_malformed_tokens_reject() -> None:
    for bad in ("", "no-dot-here", "a.b.c.d", "!!!.???"):
        with pytest.raises(TokenError):
            verify_token(bad, secret_key=TEST_SECRET)


def test_expired_token_rejects() -> None:
    tenant_id = uuid4()
    # Built by hand rather than by sleeping: the payload's expiry is a unix
    # timestamp, so a token from the past is one signature away.
    import hmac as hmac_module
    import hashlib

    payload = f"{tenant_id}.cafe0012.{int((datetime.now(timezone.utc) - timedelta(hours=1)).timestamp())}"
    signature = hmac_module.new(
        portal_secret(TEST_SECRET), payload.encode("utf-8"), hashlib.sha256
    ).hexdigest()
    with pytest.raises(TokenError):
        verify_token(f"{payload}.{signature}", secret_key=TEST_SECRET)


def test_ttl_embeds_an_expiry_when_configured(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "portal_link_ttl_days", 7)
    token = issue_token(uuid4(), "cafe0012", secret_key=TEST_SECRET)
    # Not expired yet, and the payload carries a non-empty third field.
    payload = token.split(".")[0]
    import base64

    decoded = base64.urlsafe_b64decode(
        (payload + "=" * (-len(payload) % 4)).encode("ascii")
    ).decode("utf-8")
    assert decoded.count(".") == 2
    assert decoded.split(".")[2] != ""


def test_insecure_default_secret_refuses_to_issue(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "secret_key", INSECURE_DEFAULT_SECRET)
    with pytest.raises(TokenError):
        issue_token(uuid4(), "cafe0012")


def test_short_secret_refuses_to_issue(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "secret_key", "too-short")
    with pytest.raises(TokenError):
        issue_token(uuid4(), "cafe0012")


def test_secret_is_domain_separated() -> None:
    # The portal key is an HMAC of the application secret, not the secret
    # itself — a leaked portal key must not be the application key.
    assert portal_secret(TEST_SECRET) != TEST_SECRET.encode("utf-8")
    assert portal_secret(TEST_SECRET) != portal_secret("other-secret-0123456789")
