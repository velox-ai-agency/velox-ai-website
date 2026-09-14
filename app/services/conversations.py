"""Conversation lookup and creation."""

import logging
from uuid import UUID

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.conversation import Conversation
from app.models.message import Message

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


async def list_conversations(
    session: AsyncSession,
    tenant_id: UUID,
    *,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Conversation], int]:
    """List a tenant's conversations, most recently active first.

    Offset pagination is fine at an SME's scale (hundreds of conversations);
    it degrades at large offsets, where keyset pagination on ``updated_at``
    is the upgrade. Noted here so the switch is a deliberate change rather
    than a mystery slow page.

    Args:
        session: Open database session.
        tenant_id: Owning tenant.
        limit: Page size.
        offset: Rows to skip.

    Returns:
        ``(conversations, total)`` — the page and how many the tenant has in
        all, so the template can render pagination without a second helper.
    """
    result = await session.execute(
        select(Conversation)
        .where(Conversation.tenant_id == tenant_id)
        .order_by(Conversation.updated_at.desc())
        .limit(limit)
        .offset(offset)
    )
    conversations = list(result.scalars().all())
    total = (
        await session.execute(
            select(func.count())
            .select_from(Conversation)
            .where(Conversation.tenant_id == tenant_id)
        )
    ).scalar_one()
    return conversations, total


async def get_conversation(
    session: AsyncSession, tenant_id: UUID, conversation_id: UUID
) -> Conversation:
    """Fetch one conversation, scoped to the tenant in the WHERE clause.

    As with documents, filtering by ``(tenant_id, id)`` together makes a
    foreign id simply not found — the portal returns 404 and never confirms
    that another tenant's conversation exists.

    Args:
        session: Open database session.
        tenant_id: Owning tenant.
        conversation_id: Conversation to fetch.

    Returns:
        The conversation.

    Raises:
        LookupError: If no such conversation belongs to this tenant.
    """
    conversation = (
        await session.execute(
            select(Conversation).where(
                Conversation.tenant_id == tenant_id,
                Conversation.id == conversation_id,
            )
        )
    ).scalar_one_or_none()
    if conversation is None:
        raise LookupError(
            f"conversation {conversation_id} not found for tenant {tenant_id}"
        )
    return conversation


async def list_messages(
    session: AsyncSession,
    tenant_id: UUID,
    conversation_id: UUID,
    *,
    limit: int = 100,
    offset: int = 0,
) -> list[Message]:
    """Read one conversation's messages, oldest first.

    Args:
        session: Open database session.
        tenant_id: Owning tenant.
        conversation_id: Conversation to read, already tenant-scoped by the
            caller — the filter is repeated here so this function is safe on
            its own.
        limit: Maximum messages to return.
        offset: Messages to skip (for "older" pagination, newest pages last).

    Returns:
        The messages, oldest first within the requested window.
    """
    result = await session.execute(
        select(Message)
        .where(
            Message.tenant_id == tenant_id,
            Message.conversation_id == conversation_id,
        )
        .order_by(Message.created_at.desc(), Message.id.desc())
        .limit(limit)
        .offset(offset)
    )
    # Fetched newest-first so the LIMIT takes the most recent window;
    # reversed so the reader sees the thread in the order it happened.
    return list(reversed(result.scalars().all()))


def mask_peer(peer: str) -> str:
    """Mask the middle of a customer identifier for display.

    The conversation viewer answers "what did the bot say", not "give me a
    contact list": the default view hides the middle of every number, so a
    screen share or a stray screenshot does not leak customer PII, while the
    per-row reveal keeps the viewer useful when the owner needs the number.

    Args:
        peer: A channel-native identifier — a phone number, a WhatsApp JID,
            a Telegram chat id.

    Returns:
        The masked form, e.g. ``20123••••••@s.whatsapp.net``.
    """
    if "@" in peer:
        local, _, domain = peer.partition("@")
        return f"{_mask_local(local)}@{domain}"
    return _mask_local(peer)


def _mask_local(local: str) -> str:
    """Mask the local part of an identifier, keeping head and tail."""
    if len(local) <= 4:
        return local
    head, tail = 2, 2
    return f"{local[:head]}{'•' * (len(local) - head - tail)}{local[-tail:]}"
