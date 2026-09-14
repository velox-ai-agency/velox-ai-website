"""documents table and tenants.portal_salt for the customer portal

Adds two things the portal needs:

- ``documents``: the full, editable text of each knowledge document. Until now
  only *chunks* were stored (``knowledge_base``), overlapping by
  ``rag_chunk_overlap`` characters, so the original text could not be
  reconstructed — the owner's own content was effectively write-only. This
  table becomes the source of truth; the chunk table is a derived index.
- ``tenants.portal_salt``: the per-tenant revocation key for portal links. A
  link's signature covers it, so rotating it kills every link ever issued for
  that tenant.

Also adds the composite indexes the portal's lists need: conversations by
``(tenant_id, updated_at)`` for the viewer's ordering, and messages by
``(conversation_id, created_at)`` for reading a thread.

**This must be applied before any code that writes these runs, tests
included.** ``app.core.database.init_db`` calls ``Base.metadata.create_all``,
which creates missing *tables* but never adds a *column* to an existing one —
and the test suite runs against the same Postgres database as the application.
Existing tenants get their ``documents`` rows by re-running
``scripts/ingest.py --tenant <slug> --prune`` against the same files, not by a
backfill: their chunk text overlaps and cannot be losslessly reconstructed.

Revision ID: a71c2f0d94e3
Revises: c3d7e91b40af
Create Date: 2026-09-14 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a71c2f0d94e3'
down_revision: Union[str, Sequence[str], None] = 'c3d7e91b40af'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'documents',
        sa.Column('id', sa.dialects.postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            'tenant_id',
            sa.dialects.postgresql.UUID(as_uuid=True),
            sa.ForeignKey('tenants.id', ondelete='CASCADE'),
            nullable=False,
        ),
        sa.Column(
            'title',
            sa.String(length=255),
            nullable=False,
            comment="Document title; also the identity chunks are replaced by",
        ),
        sa.Column('content', sa.Text(), nullable=False),
        sa.Column(
            'status',
            sa.String(length=16),
            nullable=False,
            server_default='published',
            comment="published: chunks are in the retrieval index. draft: held for "
            "the owner's review — the ONLY state an uploaded file's extraction may "
            "enter, so a misread number can never reach a customer unreviewed.",
        ),
        sa.Column(
            'source',
            sa.String(length=16),
            nullable=False,
            server_default='portal',
            comment="Where the document came from: ingest (CLI import) or portal "
            "(owner edit or upload)",
        ),
        sa.Column(
            'created_at', sa.DateTime(), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            'updated_at', sa.DateTime(), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint('tenant_id', 'title', name='uq_documents_tenant_title'),
    )
    op.create_index(
        'ix_documents_tenant_id', 'documents', ['tenant_id'], unique=False
    )

    op.add_column(
        'tenants',
        sa.Column(
            'portal_salt',
            sa.String(length=64),
            nullable=False,
            server_default='',
            comment="Revocation key for the owner's portal link. The link's "
            "signature covers this value, so rotating it invalidates every link "
            "ever issued for the tenant — that, not expiry, is the primary "
            "control, because the owner bookmarks the link. Empty means issue one "
            "on first use.",
        ),
    )

    op.create_index(
        'ix_conversations_tenant_updated',
        'conversations',
        ['tenant_id', sa.text('updated_at DESC')],
        unique=False,
    )
    op.create_index(
        'ix_messages_conversation_created',
        'messages',
        ['conversation_id', 'created_at'],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index('ix_messages_conversation_created', table_name='messages')
    op.drop_index('ix_conversations_tenant_updated', table_name='conversations')
    op.drop_column('tenants', 'portal_salt')
    op.drop_index('ix_documents_tenant_id', table_name='documents')
    op.drop_table('documents')
