"""a reminder on an entry and the people related to it

Revision ID: 0112
Revises: 0111
Create Date: 2027-01-18 12:00:00

`reminder` is what the person wants to come back to, with an optional day; `related` lists who has
to do with the entry. Both texts are sealed and neither changes a total.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0112"
down_revision: str | None = "0111"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ENTRIES = "finance_transactions"
_CHECK = "ck_finance_transactions__reminder_day_of_reminder"


def upgrade() -> None:
    op.add_column(_ENTRIES, sa.Column("reminder", sa.LargeBinary(), nullable=True))
    op.add_column(_ENTRIES, sa.Column("reminder_on", sa.Date(), nullable=True))
    op.add_column(_ENTRIES, sa.Column("related", sa.LargeBinary(), nullable=True))
    op.create_check_constraint(
        op.f(_CHECK), _ENTRIES, "reminder_on IS NULL OR reminder IS NOT NULL"
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_CHECK), _ENTRIES, type_="check")
    for column in ("related", "reminder_on", "reminder"):
        op.drop_column(_ENTRIES, column)
