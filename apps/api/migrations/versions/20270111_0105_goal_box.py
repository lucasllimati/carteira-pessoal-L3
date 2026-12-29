"""a goal may follow a savings box; the bank's own total says which bank

Revision ID: 0105
Revises: 0104
Create Date: 2027-01-11 12:00:00

A goal follows the balance of an account or of a savings box, never both. The totals read from
the bank were always Nubank's; other banks' boxes now come too.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0105"
down_revision: str | None = "0104"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_FK = "fk_objectives__user_id_holding_id__holdings"
_CHECK = "ck_objectives__one_source"


def upgrade() -> None:
    op.add_column("objectives", sa.Column("holding_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f(_FK),
        "objectives",
        "holdings",
        ["user_id", "holding_id"],
        ["user_id", "id"],
        ondelete="SET NULL (holding_id)",
    )
    op.create_check_constraint(
        op.f(_CHECK), "objectives", "account_id IS NULL OR holding_id IS NULL"
    )
    op.add_column(
        "finance_bank_boxes",
        sa.Column("bank", sa.String(60), server_default="Nubank", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("finance_bank_boxes", "bank")
    op.drop_constraint(op.f(_CHECK), "objectives")
    op.drop_constraint(op.f(_FK), "objectives")
    op.drop_column("objectives", "holding_id")
