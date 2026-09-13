"""Telegram webhook router for the surgical assistant."""

from fastapi import APIRouter, Request, Response
from app.core.config import settings

router = APIRouter()


@router.post("/webhook/telegram-medical")
async def telegram_medical_webhook(request: Request) -> Response:
    """
    Telegram webhook endpoint for the surgical assistant.
    Returns HTTP 200 OK immediately and queues to ARQ worker.
    """
    if not settings.telegram_medical_bot_token:
        return Response(status_code=200)

    try:
        payload = await request.json()
        message = payload.get("message") or payload.get("edited_message")
        if not message:
            return Response(status_code=200)

        # Queue to ARQ worker for async processing
        from app.core.redis import get_redis
        redis = await get_redis()
        await redis.lpush(
            "surgical_webhook_queue",
            __import__("json").dumps(message),
        )
        await redis.expire("surgical_webhook_queue", 30)

    except Exception as e:
        import logging
        logging.getLogger(__name__).error(f"Webhook error: {e}")

    return Response(status_code=200)
