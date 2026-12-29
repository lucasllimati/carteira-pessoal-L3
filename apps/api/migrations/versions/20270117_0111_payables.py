"""what the person owes to someone

Revision ID: 0111
Revises: 0110
Create Date: 2027-01-17 12:00:00

A purchase someone else paid for the person, the day to remember to pay, and the entry that paid
it. Who and what for are sealed.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0111"
down_revision: str | None = "0110"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "finance_payables"


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("who", sa.LargeBinary(), nullable=False),
        sa.Column("note", sa.LargeBinary(), nullable=True),
        sa.Column("amount", sa.Numeric(20, 2), nullable=False),
        sa.Column("bought_on", sa.Date(), nullable=True),
        sa.Column("remind_on", sa.Date(), nullable=True),
        sa.Column("paid_on", sa.Date(), nullable=True),
        sa.Column("payment_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{_TABLE}")),
        sa.CheckConstraint("amount > 0", name=op.f(f"ck_{_TABLE}__amount_positive")),
        sa.CheckConstraint(
            "payment_id IS NULL OR paid_on IS NOT NULL", name=op.f(f"ck_{_TABLE}__payment_of_paid")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f(f"fk_{_TABLE}__user_id__users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "payment_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            name=op.f(f"fk_{_TABLE}__user_id_payment_id__finance_transactions"),
            ondelete="SET NULL (payment_id)",
        ),
    )
    op.create_index(op.f(f"ix_{_TABLE}__user_id_payment_id"), _TABLE, ["user_id", "payment_id"])


def downgrade() -> None:
    op.drop_table(_TABLE)
