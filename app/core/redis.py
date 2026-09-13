"""Redis connection singleton."""

from redis.asyncio import Redis

from app.core.config import settings

_redis_client: Redis | None = None


async def get_redis() -> Redis:
    """Get or create the Redis connection singleton."""
    global _redis_client
    if _redis_client is None:
        _redis_client = Redis.from_url(
            settings.redis_url,
            decode_responses=True,
        )
    return _redis_client


async def close_redis() -> None:
    """Close the Redis connection."""
    global _redis_client
    if _redis_client is not None:
        # redis-py 5.x deprecates close() in favour of aclose().
        await _redis_client.aclose()
        _redis_client = None
