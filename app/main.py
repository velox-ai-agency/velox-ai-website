"""FastAPI application entrypoint.

Run with::

    .venv/bin/uvicorn app.main:app --reload
"""

import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from app.api.admin import router as admin_router
from app.api.chat import router as chat_router
from app.api.health import router as health_router
from app.api.ffmpeg import router as ffmpeg_router
from app.api.portal import router as portal_router
from app.api.webhooks import router as webhook_router
from app.core.arq import close_arq_pool
from app.core.config import settings
from app.core.database import close_db
from app.core.logging import configure_logging
from app.core.redis import close_redis
from app.portal.templates import PROJECT_ROOT, render, resolve_language
from app.portal.tokens import (
    INSECURE_DEFAULT_SECRET,
    TokenError,
)

configure_logging(settings.log_level, json_output=settings.log_format == "json")
logger = logging.getLogger(__name__)


async def invalid_link_page(request: Request, exc: TokenError) -> HTMLResponse:
    """Render one rejection page for every portal auth failure.

    A tampered token, an unknown tenant, a deactivated tenant and a revoked
    link are indistinguishable here by design: the page must not confirm
    whether a tenant exists. The reason is logged server-side only.

    Args:
        request: The rejected request.
        exc: The token error; its message is deliberately not shown.

    Returns:
        The invalid-link page, with a 403 status.
    """
    logger.info("portal.auth_rejected path=%s", request.url.path)
    return render(
        request,
        "invalid.html",
        resolve_language(request),
        status_code=403,
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Release pooled connections and the ARQ pool on shutdown.

    Args:
        app: The FastAPI application.

    Yields:
        None, for the duration of the application's life.
    """
    logger.info("app.startup")
    # An unset webhook secret is not an error the application can act on, but it
    # is a security posture, and the only moment it is cheap to notice is here.
    # Said once at startup rather than per request: on the request path it would
    # be one warning per customer message.
    if not settings.evolution_webhook_secret:
        logger.warning(
            "app.evolution_webhook_unauthenticated — EVOLUTION_WEBHOOK_SECRET is "
            "unset, so POST /webhook/evolution accepts messages from anyone who "
            "knows the URL"
        )
    # Same posture, higher stakes: the portal signs its links with this key,
    # so the placeholder default would make every link forgeable — full read
    # access to a tenant's knowledge and their customers' conversations.
    # Issuing already refuses; this warning is the nudge to fix it before a
    # link is ever handed out.
    if settings.portal_enabled and settings.secret_key == INSECURE_DEFAULT_SECRET:
        logger.warning(
            "app.portal_insecure_secret — SECRET_KEY is the insecure default, "
            "so /portal cannot issue links. Set a real SECRET_KEY (>= 32 "
            "characters) in .env"
        )
    try:
        yield
    finally:
        logger.info("app.shutdown")
        await close_arq_pool()
        await close_redis()
        await close_db()


app = FastAPI(
    title="Velox-AI",
    version="0.1.0",
    description="Multi-tenant AI assistant backend for WhatsApp/Telegram",
    lifespan=lifespan,
)

# The demo sites are static pages served from a different origin, so their
# widgets cannot reach this API without CORS. Until now nothing here was
# browser-facing — every caller was a webhook — which is why this is new
# rather than merely widened.
#
# Scoped to the configured origins and to the two methods the widgets use.
# `*` would make any page on the internet able to spend the tenant's model
# budget through a visitor's browser, and would do it silently. Credentials
# stay off: the chat route authenticates with nothing, so there is no cookie
# or header whose authority needs to travel.
if settings.cors_origin_list:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type"],
        max_age=600,
    )
    logger.info("app.cors origins=%s", ",".join(settings.cors_origin_list))

app.include_router(webhook_router)
app.include_router(health_router)
app.include_router(ffmpeg_router)
app.include_router(chat_router)
if settings.portal_enabled:
    app.include_router(portal_router)
    app.include_router(admin_router)
    app.add_exception_handler(TokenError, invalid_link_page)
    app.mount(
        "/static",
        StaticFiles(directory=str(PROJECT_ROOT / "static")),
        name="static",
    )
