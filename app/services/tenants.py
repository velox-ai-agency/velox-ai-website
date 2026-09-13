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


async def get_or_create_default_tenant(session: AsyncSession) -> Tenant:
    """Fetch the default tenant, creating it on first run.

    Args:
        session: Open database session.

    Returns:
        The default tenant, persisted.
    """
    result = await session.execute(
        select(Tenant).where(Tenant.slug == settings.default_tenant_slug)
    )
    tenant = result.scalar_one_or_none()
    if tenant is not None:
        return tenant

    tenant = Tenant(
        name="Default Workspace",
        slug=settings.default_tenant_slug,
        dialect="egyptian",
        plan="free",
    )
    session.add(tenant)
    await session.flush()
    logger.info("tenant.created slug=%s id=%s", tenant.slug, tenant.id)
    return tenant
