"""FastAPI application entrypoint.

Run with::

    .venv/bin/uvicorn app.main:app --reload
"""

import logging
from contextlib import asynccontextmanager
from collections.abc import AsyncIterator

from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.webhooks import router as webhook_router
from app.core.arq import close_arq_pool
from app.core.config import settings
from app.core.database import close_db
from app.core.logging import configure_logging
from app.core.redis import close_redis

configure_logging(settings.log_level, json_output=settings.log_format == "json")
logger = logging.getLogger(__name__)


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

app.include_router(webhook_router)
app.include_router(health_router)
