"""savings boxes: name, description and the bank's own total

Revision ID: 0103
Revises: 0102
Create Date: 2027-01-09 12:00:00

A box is a fixed income holding the person marks as such. The bank only tells the deposits and
the rate, never the box name, so its total is kept per rate, apart from the holdings.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0103"
down_revision: str | None = "0102"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECK = "ck_holdings__box_is_fixed_income"
_TABLE = "finance_bank_boxes"


def upgrade() -> None:
    op.add_column(
        "holdings", sa.Column("is_box", sa.Boolean(), server_default=sa.false(), nullable=False)
    )
    op.add_column("holdings", sa.Column("description", sa.String(300), nullable=True))
    op.create_check_constraint(
        op.f(_CHECK),
        "holdings",
        "NOT is_box OR (currency = 'BRL' AND asset_class = 'renda_fixa')",
    )
    op.create_table(
        _TABLE,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("cdi_pct", sa.Numeric(9, 4), nullable=True),
        sa.Column("gross", sa.Numeric(20, 2), nullable=False),
        sa.Column("net", sa.Numeric(20, 2), nullable=False),
        sa.Column("deposits", sa.Integer(), nullable=False),
        sa.Column("seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "gross >= 0 AND net >= 0 AND deposits > 0",
            name=op.f("ck_finance_bank_boxes__amounts_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_bank_boxes__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_bank_boxes")),
    )
    op.create_index(op.f("ix_finance_bank_boxes__user_id"), _TABLE, ["user_id"])


def downgrade() -> None:
    op.drop_table(_TABLE)
    op.drop_constraint(op.f(_CHECK), "holdings")
    op.drop_column("holdings", "description")
    op.drop_column("holdings", "is_box")
