"""Which tenant an inbound message belongs to.

Every message must be attributed before it reaches the database, and getting
this wrong is silent: the bot answers confidently from the wrong knowledge base.
That is not hypothetical — the Telegram route passed ``identifier=None``, so
every message fell through to the seeded ``default`` tenant, which has no
documents, and the bot told customers it had no products. These tests pin the
resolution order and, just as importantly, pin its *scope*: pinning Telegram
must not move WhatsApp.
"""

from uuid import UUID

import pytest

from app.core.config import settings
from app.core.database import async_session_factory
from app.core.redis import get_redis
from app.models.tenant import Tenant
from app.services.tenants import bind_channel, resolve_tenant_id
from tests.conftest import (
    TEST_CHANNEL,
    TEST_PEER,
    TEST_TENANT_SLUG,
    telegram_update,
)

OTHER_SLUG = "pytest-other-tenant"


async def test_unset_pin_falls_back_to_the_default_tenant(
    tenant_id: UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An unconfigured deployment keeps the old behaviour."""
    monkeypatch.setattr(settings, "telegram_tenant_slug", "")
    async with async_session_factory() as session:
        assert await resolve_tenant_id(session, "telegram") == tenant_id


async def test_pin_resolves_to_that_tenant(
    tenant_id: UUID, other_tenant: tuple[UUID, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """A configured slug is what the bot answers for."""
    other_id, _ = other_tenant
    monkeypatch.setattr(settings, "telegram_tenant_slug", OTHER_SLUG)
    async with async_session_factory() as session:
        assert await resolve_tenant_id(session, "telegram") == other_id


async def test_unknown_pin_falls_back_rather_than_dropping(
    tenant_id: UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A typo costs a wrong answer, never a swallowed message.

    Failing closed here would take the bot offline over a config typo, and the
    operator would see silence rather than an error. It logs instead.
    """
    monkeypatch.setattr(settings, "telegram_tenant_slug", "no-such-tenant")
    async with async_session_factory() as session:
        assert await resolve_tenant_id(session, "telegram") == tenant_id


async def test_deactivated_pin_falls_back(
    tenant_id: UUID, other_tenant: tuple[UUID, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """Deactivating the pinned tenant degrades to the default.

    The lookup filters on ``is_active``, so a tenant an operator switched off
    is treated as one that does not exist, exactly as the public chat endpoint
    does.
    """
    other_id, _ = other_tenant
    monkeypatch.setattr(settings, "telegram_tenant_slug", OTHER_SLUG)
    async with async_session_factory() as session:
        tenant = await session.get(Tenant, other_id)
        assert tenant is not None
        tenant.is_active = False
        await session.commit()

    async with async_session_factory() as session:
        assert await resolve_tenant_id(session, "telegram") == tenant_id


async def test_pin_does_not_move_other_channels(
    tenant_id: UUID, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The pin is Telegram's alone.

    Evolution resolves per instance because one deployment serves several
    WhatsApp numbers; letting a Telegram setting reach it would silently
    repoint every unbound WhatsApp number at the wrong business.
    """
    monkeypatch.setattr(settings, "telegram_tenant_slug", OTHER_SLUG)
    async with async_session_factory() as session:
        assert await resolve_tenant_id(session, "evolution") == tenant_id


async def test_cached_binding_beats_the_pin(
    tenant_id: UUID, other_tenant: tuple[UUID, str], monkeypatch: pytest.MonkeyPatch
) -> None:
    """The rebind path still wins, so an operator need not restart.

    This is the one place the expiring Redis cache earns its keep: rebinding a
    live bot between demos without touching configuration. ``other_tenant`` is
    requested but not unpacked — it has to exist for the pin to be a *working*
    one, otherwise the binding would be beating a slug that resolves to
    nothing and the test would pass for the wrong reason.
    """
    monkeypatch.setattr(settings, "telegram_tenant_slug", OTHER_SLUG)
    await bind_channel(tenant_id, "telegram", "some-bot")

    async with async_session_factory() as session:
        resolved = await resolve_tenant_id(session, "telegram", "some-bot")
    assert resolved == tenant_id


async def test_webhook_buffers_under_the_pinned_tenant(
    client, tenant_id: UUID, other_tenant: tuple[UUID, str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """End to end: the configured slug is what the webhook actually uses.

    Asserted through the buffer key rather than the resolver, because the
    defect this replaces lived in the wiring — the resolver was never called
    with anything that could have distinguished the tenants.
    """
    other_id, _ = other_tenant
    monkeypatch.setattr(settings, "telegram_tenant_slug", OTHER_SLUG)

    response = await client.post(
        "/webhook/telegram", json=telegram_update("عندكم ايه؟", 901)
    )
    assert response.status_code == 200

    redis = await get_redis()
    pinned = await redis.lrange(
        f"deb:msgs:{other_id}:{TEST_CHANNEL}:{TEST_PEER}", 0, -1
    )
    fell_through = await redis.lrange(
        f"deb:msgs:{tenant_id}:{TEST_CHANNEL}:{TEST_PEER}", 0, -1
    )
    try:
        assert len(pinned) == 1
        assert fell_through == []
    finally:
        # The autouse purge only clears the suite's own tenant, and this test
        # deliberately buffers under another one.
        async for key in redis.scan_iter(match=f"deb:*:{other_id}:*"):
            await redis.delete(key)


async def test_pinned_slug_is_not_the_default_slug() -> None:
    """Guards the fixture, not the code.

    ``tests/conftest.py`` aborts the session if ``default_tenant_slug`` is not
    the test slug, because cleanup deletes that tenant's data. A future edit
    that pins Telegram by overwriting ``default_tenant_slug`` instead of using
    the dedicated setting would therefore disable the guard's meaning — this
    states the invariant the isolation depends on.
    """
    assert settings.default_tenant_slug == TEST_TENANT_SLUG
