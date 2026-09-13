"""Conversation lookup and creation."""

import logging
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import Conversation

logger = logging.getLogger(__name__)


async def get_or_create_conversation(
    session: AsyncSession,
    tenant_id: UUID,
    channel: str,
    peer: str,
) -> Conversation:
    """Fetch the tenant's active conversation with a peer, creating it if absent.

    Args:
        session: Open database session.
        tenant_id: Owning tenant.
        channel: Messaging channel.
        peer: Channel-side user identifier.

    Returns:
        The active conversation, persisted.
    """
    result = await session.execute(
        select(Conversation).where(
            Conversation.tenant_id == tenant_id,
            Conversation.channel == channel,
            Conversation.customer_phone == peer,
            Conversation.status == "active",
        )
    )
    conversation = result.scalar_one_or_none()
    if conversation is not None:
        return conversation

    conversation = Conversation(
        tenant_id=tenant_id,
        customer_phone=peer,
        channel=channel,
        status="active",
    )
    session.add(conversation)
    await session.flush()
    logger.info(
        "conversation.created tenant=%s channel=%s peer=%s id=%s",
        tenant_id,
        channel,
        peer,
        conversation.id,
    )
    return conversation
