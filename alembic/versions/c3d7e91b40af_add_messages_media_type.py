"""record where an inbound turn came from

Adds ``messages.media_type``: set to ``'voice'`` when any part of a user turn
arrived as a voice note, NULL for plain text.

It exists because a transcript is indistinguishable from something the customer
typed once it is in ``content``, and "how many customers speak rather than type"
stops being answerable after the fact. That number decides whether the Groq
dependency is load-bearing or a nicety.

**This must be applied before any code that writes the column runs**, tests
included. ``app.core.database.init_db`` calls ``Base.metadata.create_all``,
which creates missing *tables* but never adds a *column* to an existing one —
and the test suite runs against the same Postgres database as the application,
since only Redis is isolated. So a suite run against an unmigrated database
fails every message insert rather than skipping the column.

Revision ID: c3d7e91b40af
Revises: b91cc11505c1
Create Date: 2026-09-13 12:04:11.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c3d7e91b40af'
down_revision: Union[str, Sequence[str], None] = 'b91cc11505c1'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        'messages',
        sa.Column(
            'media_type',
            sa.String(length=20),
            nullable=True,
            comment="Where an inbound user turn came from: 'voice' when any part "
            "of the burst was spoken, NULL for plain text. Assistant turns are "
            "always NULL. Recorded rather than inferred because the transcript in "
            "content is indistinguishable from something the customer typed, and "
            "'how many customers speak rather than type' is not answerable after "
            "the fact.",
        ),
    )


def downgrade() -> None:
    op.drop_column('messages', 'media_type')
