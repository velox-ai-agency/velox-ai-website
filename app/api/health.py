"""Operations endpoints."""

import logging

from fastapi import APIRouter
from sqlalchemy import text

from app.core.database import engine
from app.core.redis import get_redis

logger = logging.getLogger(__name__)

router = APIRouter(tags=["ops"])


@router.get("/health")
async def health() -> dict[str, object]:
    """Report connectivity to the services Velox-AI depends on.

    Returns:
        A dict with per-dependency status. Overall status is ``ok`` only when
        every dependency responds; the endpoint itself always returns 200 so it
        doubles as a liveness probe.
    """
    checks: dict[str, str] = {}

    try:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
        checks["database"] = "ok"
    except Exception as exc:  # noqa: BLE001 - surfaced in the response body
        logger.warning("health.database_failed error=%s", exc)
        checks["database"] = "error"

    try:
        redis = await get_redis()
        await redis.ping()
        checks["redis"] = "ok"
    except Exception as exc:  # noqa: BLE001
        logger.warning("health.redis_failed error=%s", exc)
        checks["redis"] = "error"

    healthy = all(status == "ok" for status in checks.values())
    return {"status": "ok" if healthy else "degraded", "checks": checks}
