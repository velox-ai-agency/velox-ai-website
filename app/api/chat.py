"""Public demo chat.

The showcase sites are static pages on a different origin from this API, so
this is the one route that is both unauthenticated and expensive: every call
is a model invocation plus an embedding call for retrieval. Two things follow
from that, and they shape the whole module.

The tenant comes from the URL, not from a signed token. ``is_active`` is part
of the lookup and a miss is a uniform 404, so a caller cannot use this route
to discover which tenants exist.

Nothing is written. The reply is built with ``preview_reply``, the same
zero-write path the portal's test box uses, so demo traffic cannot create
conversations, cannot grow a message table, and leaves nothing to clean up.
The cost of that choice is honest and worth stating: the admin panel's
"recent conversations" shows real channel traffic, not widget traffic.
"""

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.database import get_db
from app.core.redis import get_redis
from app.services.llm import LLMError
from app.services.replies import preview_reply
from app.services.tenants import get_active_tenant_by_slug

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/chat", tags=["chat"])


class ChatRequest(BaseModel):
    """One customer turn from a demo widget."""

    message: str = Field(
        min_length=1,
        description="The customer's message, in whatever language they typed it",
    )


class ChatResponse(BaseModel):
    """The grounded answer and where it came from."""

    reply: str
    sources: list[str] = Field(
        default_factory=list,
        description="Titles of the knowledge documents the answer was grounded "
        "in. Empty means the reply came from the model alone, which is worth "
        "showing: a demo that surfaces its sources is demonstrating that it "
        "answers from the business's own knowledge rather than from guesswork.",
    )
    model: str = Field(description="Which model in the fallback chain answered")


def _client_ip(request: Request) -> str:
    """Identify the caller for rate-limiting purposes.

    Behind the Cloudflare tunnel ``request.client.host`` is cloudflared, so
    every visitor would share one bucket and the first busy demo would lock
    out the rest. Cloudflare writes ``CF-Connecting-IP`` at its edge and
    overwrites any value a client sends, so through the tunnel it is the
    trustworthy one. ``X-Forwarded-For`` is deliberately not consulted: it is
    append-only, so reading it here would let a caller mint a fresh identity
    per request and walk straight past the limit.

    This is honest only while the origin is reachable exclusively through the
    tunnel. Exposing the port directly would make the header client-controlled
    and the per-IP limit decorative.

    Args:
        request: The inbound request.

    Returns:
        A stable identifier for the caller, or ``"unknown"``.
    """
    return request.headers.get("cf-connecting-ip") or (
        request.client.host if request.client else "unknown"
    )


async def _rate_limit(tenant_slug: str, client_ip: str) -> bool:
    """Count a demo chat call against both hourly budgets.

    Two limits, because they stop different things. The per-IP limit keeps one
    visitor — or one stuck retry loop — from consuming the whole demo. The
    per-tenant limit is the one that bounds the bill: a public link is
    shareable and its traffic arrives from many addresses, so a per-IP limit
    alone would not cap total spend.

    Keys are bucketed by the hour rather than expiring an hour after first
    use. A bursting caller would otherwise push the window's end further out
    with every request, and a flood in the first minute could hold an
    exhausted counter for the rest of the hour — including through a client
    meeting, which is the one time the demo has to work.

    Rejected calls still increment. That is inherent to incrementing before
    the decision, and it is the harmless direction: the counter cannot be
    used to extend its own window, since the bucket rolls over on the hour
    regardless.

    Args:
        tenant_slug: The tenant being addressed.
        client_ip: Caller identity from ``_client_ip``.

    Returns:
        True if the call may proceed, False if either budget is spent.
    """
    bucket = datetime.now(timezone.utc).strftime("%Y%m%d%H")
    redis = await get_redis()

    per_ip_key = f"chat:ip:{tenant_slug}:{client_ip}:{bucket}"
    per_tenant_key = f"chat:tenant:{tenant_slug}:{bucket}"

    per_ip = await redis.incr(per_ip_key)
    if per_ip == 1:
        # Two hours so a bucket is never evicted while it is still current.
        await redis.expire(per_ip_key, 7200)

    per_tenant = await redis.incr(per_tenant_key)
    if per_tenant == 1:
        await redis.expire(per_tenant_key, 7200)

    if per_ip > settings.chat_rate_limit_per_hour:
        logger.warning("chat.rate_limited scope=ip tenant=%s ip=%s", tenant_slug, client_ip)
        return False
    if per_tenant > settings.chat_tenant_rate_limit_per_hour:
        logger.warning("chat.rate_limited scope=tenant tenant=%s", tenant_slug)
        return False
    return True


@router.post("/{tenant_slug}", response_model=ChatResponse)
async def chat(
    tenant_slug: str,
    payload: ChatRequest,
    request: Request,
    session: AsyncSession = Depends(get_db),
) -> ChatResponse:
    """Answer a customer message from the tenant's own knowledge base.

    Args:
        tenant_slug: The tenant named by the demo site's URL.
        payload: The customer's message.
        request: The inbound request, for caller identity.
        session: Open database session.

    Returns:
        The reply, the documents it was grounded in, and the model used.

    Raises:
        HTTPException: 404 for an unknown or inactive tenant, 422 for a
            message that is empty after stripping or over the length cap,
            429 when a budget is spent, 503 when every model in the fallback
            chain failed.
    """
    message = payload.message.strip()
    if not message:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="message must not be blank",
        )
    if len(message) > settings.chat_max_message_chars:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"message must be at most {settings.chat_max_message_chars} characters",
        )

    tenant = await get_active_tenant_by_slug(session, tenant_slug)
    if tenant is None:
        # Same answer for a slug that never existed and one that was switched
        # off. Distinguishing them would turn this route into a way to
        # enumerate tenants.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not found")

    if not await _rate_limit(tenant_slug, _client_ip(request)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="too many messages, please try again later",
        )

    try:
        result = await preview_reply(session, tenant.id, message)
    except LookupError:
        # The tenant was deleted between the lookup above and the reply.
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="not found")
    except LLMError:
        logger.exception("chat.llm_failed tenant=%s", tenant_slug)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="the assistant is temporarily unavailable",
        )

    logger.info(
        "chat.replied tenant=%s model=%s sources=%d chars=%d",
        tenant_slug,
        result.model,
        len(result.sources),
        len(result.text),
    )
    return ChatResponse(reply=result.text, sources=result.sources, model=result.model)
