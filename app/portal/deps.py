"""Portal request dependencies.

``current_tenant`` is the ONLY way a portal route learns who is calling. A
tenant id never arrives from a form field or a query parameter — it comes from
the token the dependency verified, which is what makes cross-tenant access a
structural impossibility rather than something every route has to remember.
"""

import logging
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.database import get_db
from app.models.tenant import Tenant
from app.portal.tokens import TokenError, verify_token

logger = logging.getLogger(__name__)

TOKEN_COOKIE = "velox_portal_token"


async def current_tenant(
    request: Request, session: AsyncSession = Depends(get_db)
) -> Tenant:
    """Resolve the caller's tenant from the token in the URL or cookie.

    The token rides the query string on the owner's first entry (it is the
    link we sent them) and is then kept in a cookie so navigating the portal
    does not require carrying it through every internal link.

    Args:
        request: The incoming request.
        session: Database session from the app's dependency.

    Returns:
        The verified, active tenant.

    Raises:
        TokenError: If the token is missing, malformed, tampered, expired,
            revoked (signed under an old ``portal_salt``), or names an unknown
            or deactivated tenant. All rejections look identical to the caller
            — see the routes, which render one page for every failure so the
            portal never confirms whether a tenant exists.
    """
    token = request.query_params.get("token") or request.cookies.get(TOKEN_COOKIE)
    if not token:
        raise TokenError("no token")

    tenant_id, signed_salt = verify_token(token)

    # The salt check IS the revocation check. verify_token proves the token
    # was signed by us for *some* salt; this comparison proves it is the
    # tenant's *current* one, so rotating the salt kills old links.
    tenant = (
        await session.execute(select(Tenant).where(Tenant.id == tenant_id))
    ).scalar_one_or_none()
    if tenant is None or not tenant.is_active:
        raise TokenError("invalid token")
    if tenant.portal_salt != signed_salt:
        raise TokenError("invalid token")

    return tenant


def tenant_id_of(tenant: Tenant) -> UUID:
    """Read a tenant's id while its attributes are certainly live.

    A route hands the ORM instance to several awaitables, any of which can
    roll back and expire it; re-loading ``tenant.id`` from async code then
    raises MissingGreenlet. Routes copy the id through here before the first
    risky await, which is the same defensive pattern the demo harness needed.

    Args:
        tenant: The dependency-resolved tenant.

    Returns:
        The tenant's id.
    """
    return tenant.id
