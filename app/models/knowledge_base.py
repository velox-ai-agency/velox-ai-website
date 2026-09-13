"""KnowledgeBase model — stores RAG documents with vector embeddings."""

from datetime import datetime
from uuid import UUID, uuid4

from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import JSON, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.config import settings
from app.core.database import Base


class KnowledgeBase(Base):
    """One retrievable chunk of tenant knowledge, with its embedding.

    A row is a *chunk*, not a document: long documents are split so that
    retrieval returns the relevant passage rather than a wall of text that
    buries it. Chunks of the same document share a ``title`` and are ordered by
    ``chunk_index``, so neighbouring chunks can be recognised and re-joined.
    """

    __tablename__ = "knowledge_base"

    id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True), primary_key=True, default=uuid4
    )
    tenant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("tenants.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False)
    chunk_index: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0",
        comment="Position of this chunk within its source document, from 0",
    )
    questions: Mapped[list[str]] = mapped_column(
        JSON, nullable=False, server_default="[]",
        comment="Customer-phrased questions this chunk answers, generated at "
        "ingest time. They exist to shape the embedding: a business writes "
        "'التوصيل والشحن' and a customer types 'الشحن بكام؟', and the two only "
        "meet if something bridges the vocabulary. Stored so that re-embedding "
        "after a model change does not require paying to generate them again.",
    )
    embedding: Mapped[list[float] | None] = mapped_column(
        HALFVEC(settings.embedding_dimension), nullable=True,
        comment="16-bit vectors, not 32-bit: pgvector cannot build an HNSW index "
        "on a vector column wider than 2000 dimensions, and the embedding model "
        "available to us emits 2048. halfvec raises that ceiling to 4000 and "
        "halves storage; the precision it gives up is far below the noise floor "
        "of the embeddings themselves.",
    )
    created_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        server_default=func.now(), onupdate=func.now(), nullable=False
    )

    __table_args__ = (
        # Approximate nearest-neighbour index over cosine distance, matching the
        # `<=>` operator retrieval uses. Without it every search is a sequential
        # scan computing a distance per row, which stops being viable well before
        # an SME's knowledge base is large.
        Index(
            "ix_knowledge_base_embedding_hnsw",
            "embedding",
            postgresql_using="hnsw",
            postgresql_ops={"embedding": "halfvec_cosine_ops"},
        ),
    )
