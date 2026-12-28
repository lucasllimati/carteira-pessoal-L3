"""what someone paid in advance inside an income, or that settled a loose loan

Revision ID: 0101
Revises: 0100
Create Date: 2027-01-07 12:00:00

One transfer may pay many expenses. What is left can be kept as the person's credit, and an
installment purchase paid at once waits for the next installments. The totals take this amount
out of the income, as they do with a reimbursement. Who paid is encrypted.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0101"
down_revision: str | None = "0100"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "finance_income_credits"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("income_id", sa.Uuid(), nullable=False),
        sa.Column("purchase_id", sa.Uuid(), nullable=True),
        sa.Column("receivable_id", sa.Uuid(), nullable=True),
        sa.Column("who", sa.LargeBinary(), nullable=False),
        sa.Column("amount", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("is_spent", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("amount > 0", name=op.f(f"ck_{_TABLE}__amount_positive")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f(f"fk_{_TABLE}__user_id__users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "income_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            name=op.f(f"fk_{_TABLE}__user_id_income_id__finance_transactions"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "purchase_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            name=op.f(f"fk_{_TABLE}__user_id_purchase_id__finance_transactions"),
            ondelete="SET NULL (purchase_id)",
        ),
        sa.ForeignKeyConstraint(
            ["receivable_id"],
            ["finance_receivables.id"],
            name=op.f(f"fk_{_TABLE}__receivable_id__finance_receivables"),
            ondelete="SET NULL",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{_TABLE}")),
    )
    for columns in (["user_id", "income_id"], ["user_id", "purchase_id"], ["receivable_id"]):
        op.create_index(op.f(f"ix_{_TABLE}__{'_'.join(columns)}"), _TABLE, columns)


def downgrade() -> None:
    op.drop_table(_TABLE)
