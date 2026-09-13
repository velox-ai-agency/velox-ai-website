"""knowledge chunk questions for ingest-time vocabulary bridging

Adds ``knowledge_base.questions``: the customer-phrased questions each chunk
answers, generated when the document is ingested and embedded alongside it.

This is the fix for the measured retrieval failure rather than a refinement.
A business writes "التوصيل والشحن"; a customer types "الشحن بكام؟". The chunk
body never contains the word "الشحن", so the question scored it 0.103 — below
any usable relevance floor — and the bot deflected on the most ordinary
question in the language. Embedding generated questions next to the chunk
bridges that gap at ingestion time, which is off the request path.

Existing rows keep an empty list and are unaffected: their vectors were built
without questions, so they retrieve exactly as they did before. Re-ingesting a
document regenerates them.

Revision ID: b91cc11505c1
Revises: d8a0a836a710
Create Date: 2026-09-13 10:36:12.001499

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b91cc11505c1'
down_revision: Union[str, Sequence[str], None] = 'd8a0a836a710'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'knowledge_base',
        sa.Column(
            'questions',
            sa.JSON(),
            server_default='[]',
            nullable=False,
            comment="Customer-phrased questions this chunk answers, generated at "
            "ingest time. They exist to shape the embedding: a business writes "
            "'التوصيل والشحن' and a customer types 'الشحن بكام؟', and the two only "
            "meet if something bridges the vocabulary. Stored so that re-embedding "
            "after a model change does not require paying to generate them again.",
        ),
    )


def downgrade() -> None:
    op.drop_column('knowledge_base', 'questions')
