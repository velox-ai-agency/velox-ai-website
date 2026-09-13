"""PromptTemplate model — dialect-aware system prompts."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import Boolean, ForeignKey, Index, String, Text, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class PromptTemplate(Base):
    """A system prompt for a tenant and Arabic dialect.

    A row with ``tenant_id`` set is that tenant's custom persona; a row with
    ``tenant_id`` NULL is the shared default for the dialect. Resolution order is
    tenant-specific first, then dialect default, then the built-in fallback in
    the prompt engine.
    """

    __tablename__ = "prompt_templates"
    __table_args__ = (
        UniqueConstraint("tenant_id", "dialect", name="uq_prompt_templates_tenant_dialect"),
        Index(
            "ix_prompt_templates_dialect_default",
            "dialect",
            postgresql_where=text("tenant_id IS NULL"),
        ),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    tenant_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
        comment="NULL marks the shared default template for the dialect",
    )
    dialect: Mapped[str] = mapped_column(
        String(20), nullable=False, index=True,
        comment="Arabic dialect: egyptian or gulf"
    )
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False)
    is_default: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now(), nullable=False
    )

    def __repr__(self) -> str:
        scope = self.tenant_id or "shared"
        return f"<PromptTemplate {scope}/{self.dialect}>"
