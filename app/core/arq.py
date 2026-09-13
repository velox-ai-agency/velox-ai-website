"""ARQ connection pool singleton.

The webhook handlers need to enqueue jobs without blocking the event loop, so the
pool is created once at startup and reused for the process lifetime.
"""

from arq import create_pool
from arq.connections import ArqRedis, RedisSettings

from app.core.config import settings

_arq_pool: ArqRedis | None = None


async def get_arq_pool() -> ArqRedis:
    """Get or create the shared ARQ Redis pool.

    Returns:
        ArqRedis: Pool used to enqueue background jobs.
    """
    global _arq_pool
    if _arq_pool is None:
        _arq_pool = await create_pool(
            RedisSettings.from_dsn(settings.redis_url),
            default_queue_name=settings.arq_queue_name,
        )
    return _arq_pool


async def close_arq_pool() -> None:
    """Close the ARQ pool and release its connections."""
    global _arq_pool
    if _arq_pool is not None:
        await _arq_pool.aclose()
        _arq_pool = None
