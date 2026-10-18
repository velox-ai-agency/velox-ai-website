"""Tenant model — represents an organization using Velox-AI."""

from datetime import datetime
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from sqlalchemy import JSON, Boolean, String, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

if TYPE_CHECKING:
    # Forward reference for the relationship() target below; imported only for
    # type-checking so the models can reference each other without a cycle.
    from app.models.conversation import Conversation


class Tenant(Base):
    """An organization/company using the Velox-AI platform."""

    __tablename__ = "tenants"
    __table_args__ = (
        {"schema": None},
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    slug: Mapped[str] = mapped_column(String(100), unique=True, nullable=False, index=True)
    dialect: Mapped[str] = mapped_column(
        String(20), nullable=False, default="egyptian",
        comment="Arabic dialect: egyptian or gulf"
    )
    plan: Mapped[str] = mapped_column(
        String(20), nullable=False, default="free",
        comment="Subscription tier: free, pro, or enterprise"
    )
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    portal_salt: Mapped[str] = mapped_column(
        String(64),
        nullable=False,
        default="",
        server_default="",
        comment="Revocation key for the owner's portal link. The link's "
        "signature covers this value, so rotating it invalidates every link "
        "ever issued for the tenant — that, not expiry, is the primary "
        "control, because the owner bookmarks the link. Empty means issue one "
        "on first use.",
    )
    embedding_model: Mapped[str] = mapped_column(
        String(100),
        nullable=False,
        default="openai/text-embedding-3-small",
        server_default="openai/text-embedding-3-small",
        comment="Embedding model for this tenant's knowledge base; "
        "changing it requires re-embedding since vector dimensions differ",
    )
    settings: Mapped[dict | None] = mapped_column(
        JSON, nullable=True,
        comment="Per-tenant configuration overrides (model, prompt, etc.)"
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now(), nullable=False
    )

    # Relationships
    conversations: Mapped[list["Conversation"]] = relationship(
        "Conversation", back_populates="tenant", cascade="all, delete-orphan"
    )
