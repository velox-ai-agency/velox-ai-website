"""Conversation model — represents a chat session."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    # Forward references for the relationship() targets below. Imported only for
    # type-checking so the models can reference each other without a cycle.
    from app.models.message import Message
    from app.models.tenant import Tenant


class Conversation(Base):
    """A conversation between a bot and a customer."""

    __tablename__ = "conversations"

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    customer_phone: Mapped[str] = mapped_column(
        String(64), nullable=False, index=True,
        comment="Channel-native peer identifier: a Telegram chat id, or a full "
        "WhatsApp JID such as 201234567890@s.whatsapp.net (24+ characters, "
        "hence wider than a phone number)",
    )
    channel: Mapped[str] = mapped_column(
        String(20), nullable=False, default="whatsapp",
        comment="Messaging channel: telegram, whatsapp, or evolution"
    )
    status: Mapped[str] = mapped_column(
        String(20), nullable=False, default="active",
        comment="Conversation status: active, closed, or paused"
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    tenant: Mapped["Tenant"] = relationship("Tenant", back_populates="conversations")
    messages: Mapped[list["Message"]] = relationship(
        "Message", back_populates="conversation", cascade="all, delete-orphan"
    )
