"""budget leftover rolls to the next month

Revision ID: 0093
Revises: 0092
Create Date: 2026-12-30 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0093"
down_revision: str | None = "0092"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "finance_budgets"
_CHECK = "ck_finance_budgets__carry_from_valid"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("carry_from", sa.Date(), nullable=True))
    op.create_check_constraint(
        op.f(_CHECK),
        _TABLE,
        "carry_from IS NULL OR (month IS NULL AND EXTRACT(DAY FROM carry_from) = 1)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_CHECK), _TABLE, type_="check")
    op.drop_column(_TABLE, "carry_from")
