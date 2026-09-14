"""Tenant resolution and lookup.

Every inbound message must be attributed to a tenant before it reaches the
database. Channel bindings map a channel identity (a Telegram bot id, an
Evolution instance name, a Meta phone number id) to a tenant, and are cached in
Redis because webhooks resolve them on every message.

Phase 2 seeds a single default tenant so the pipeline is testable end to end.
Phase 3 adds the admin API that writes real bindings.
"""

import logging
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.redis import get_redis
from app.models.tenant import Tenant

logger = logging.getLogger(__name__)

_BINDING_TTL_SECONDS = 3600


def _binding_key(channel: str, identifier: str) -> str:
    """Build the Redis key caching a channel binding."""
    return f"tenant:bind:{channel}:{identifier}"


async def bind_channel(tenant_id: UUID, channel: str, identifier: str) -> None:
    """Associate a channel identity with a tenant.

    Args:
        tenant_id: Tenant that owns the channel identity.
        channel: Messaging channel — ``telegram``, ``whatsapp``, or ``evolution``.
        identifier: Channel-side identity, e.g. an Evolution instance name.
    """
    redis = await get_redis()
    await redis.set(
        _binding_key(channel, identifier), str(tenant_id), ex=_BINDING_TTL_SECONDS
    )


async def resolve_tenant_id(
    session: AsyncSession,
    channel: str,
    identifier: str | None = None,
) -> UUID | None:
    """Resolve which tenant an inbound message belongs to.

    Looks up the channel binding cache first, then falls back to the seeded
    default tenant. Returns None only if the default tenant is missing, which
    means the database was never seeded.

    Args:
        session: Open database session.
        channel: Messaging channel.
        identifier: Channel-side identity, when the payload provides one.

    Returns:
        The tenant's UUID, or None if no tenant could be resolved.
    """
    if identifier:
        redis = await get_redis()
        cached = await redis.get(_binding_key(channel, identifier))
        if cached:
            try:
                return UUID(cached)
            except ValueError:
                logger.warning(
                    "tenant.corrupt_binding channel=%s identifier=%s", channel, identifier
                )

    return await get_default_tenant_id(session)


async def get_default_tenant_id(session: AsyncSession) -> UUID | None:
    """Return the seeded default tenant's id, if it exists."""
    result = await session.execute(
        select(Tenant.id).where(Tenant.slug == settings.default_tenant_slug)
    )
    return result.scalar_one_or_none()


async def get_active_tenant_by_slug(
    session: AsyncSession, slug: str
) -> Tenant | None:
    """Fetch a tenant by its public slug, if it is active.

    The demo sites name their tenant in the URL, so this is the one lookup
    where the caller picks the tenant rather than presenting a signed token.
    ``is_active`` sits in the WHERE clause instead of being checked afterwards,
    so a deactivated tenant is indistinguishable from one that never existed —
    the public chat endpoint answers 404 for both.

    Args:
        session: Open database session.
        slug: The tenant's public slug.

    Returns:
        The tenant, or None when no active tenant holds that slug.
    """
    result = await session.execute(
        select(Tenant).where(Tenant.slug == slug, Tenant.is_active.is_(True))
    )
    return result.scalar_one_or_none()


async def get_or_create_tenant(
    session: AsyncSession,
    slug: str,
    *,
    name: str | None = None,
    dialect: str = "egyptian",
    plan: str = "free",
) -> Tenant:
    """Fetch a tenant by slug, creating it if it does not exist.

    Separate from ``get_or_create_default_tenant`` so tooling that must not touch
    live data can own a tenant of its own — ``scripts/verify_rag.py`` ingests
    fabricated documents and deletes them again, and giving it the default tenant
    would mean it deletes real knowledge.

    Args:
        session: Open database session.
        slug: Unique tenant slug.
        name: Display name; defaults to the slug itself.
        dialect: Arabic dialect used for this tenant's replies.
        plan: Subscription tier.

    Returns:
        The tenant, persisted.
    """
    result = await session.execute(select(Tenant).where(Tenant.slug == slug))
    tenant = result.scalar_one_or_none()
    if tenant is not None:
        return tenant

    tenant = Tenant(name=name or slug, slug=slug, dialect=dialect, plan=plan)
    session.add(tenant)
    await session.flush()
    logger.info("tenant.created slug=%s id=%s", tenant.slug, tenant.id)
    return tenant


async def get_or_create_default_tenant(session: AsyncSession) -> Tenant:
    """Fetch the default tenant, creating it on first run.

    Args:
        session: Open database session.

    Returns:
        The default tenant, persisted.
    """
    return await get_or_create_tenant(
        session, settings.default_tenant_slug, name="Default Workspace"
    )
