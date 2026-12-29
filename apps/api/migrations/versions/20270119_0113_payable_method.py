"""how the person will pay, or paid, what they owe

Revision ID: 0113
Revises: 0112
Create Date: 2027-01-19 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0113"
down_revision: str | None = "0112"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "finance_payables"
_CHECK = "ck_finance_payables__method_valid"


def upgrade() -> None:
    op.add_column(_TABLE, sa.Column("method", sa.String(8), nullable=True))
    op.create_check_constraint(
        op.f(_CHECK),
        _TABLE,
        "method IS NULL OR method IN ('pix', 'cash', 'card', 'transfer', 'other')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_CHECK), _TABLE, type_="check")
    op.drop_column(_TABLE, "method")
