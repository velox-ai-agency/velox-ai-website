"""Document model — the source-of-truth text of a tenant's knowledge."""

from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


class Document(Base):
    """The full, editable text of one knowledge document.

    The retrieval index (``knowledge_base``) stores *chunks* that overlap by
    ``rag_chunk_overlap`` characters, so the original text cannot be
    reconstructed from it — which meant that until this table existed there was
    no way to show the owner their own content, let alone let them edit it.
    ``documents`` holds the text; ``knowledge_base`` is a derived index rebuilt
    from it by ``app.services.documents.save_document``.

    The title is the identity used for chunk replacement, so it is unique per
    tenant here too — the constraint mirrors what ``rag.ingest_document``
    already assumed.
    """

    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("tenant_id", "title", name="uq_documents_tenant_title"),
    )

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(
        String(255),
        nullable=False,
        comment="Document title; also the identity chunks are replaced by",
    )
    content: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="published",
        server_default="published",
        comment="published: chunks are in the retrieval index. draft: held for "
        "the owner's review — the ONLY state an uploaded file's extraction may "
        "enter, so a misread number can never reach a customer unreviewed.",
    )
    source: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="portal",
        server_default="portal",
        comment="Where the document came from: ingest (CLI import) or portal "
        "(owner edit or upload)",
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now(), nullable=False
    )
