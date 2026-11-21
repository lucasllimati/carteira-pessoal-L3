"""tax: settlement-date flag on trades and opening losses per pool

Revision ID: 0008
Revises: 0007
Create Date: 2026-11-20 12:00:00.000000

`trades.is_settlement_date`: the trade date is the settlement date from the B3
Movimentação statement, not the trading day, so the income tax month is an estimate.
Backfill marks every trade imported from that statement; trades whose date was already
corrected by another source stay marked (conservative) until that source is imported
again, which clears the flag.

`tax_opening_losses`: losses to offset from before the first ledger entry, per pool
(`comum`: stocks, ETF and BDR; `fii`: FII and Fiagro), typed by the person.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "trades",
        sa.Column(
            "is_settlement_date", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.execute(
        """
        UPDATE trades
        SET is_settlement_date = true
        FROM imports
        WHERE trades.import_id = imports.id
            AND trades.user_id = imports.user_id
            AND imports.source = 'b3_movimentacao'
        """
    )
    op.create_table(
        "tax_opening_losses",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("pool", sa.String(length=8), nullable=False),
        sa.Column("amount", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "pool IN ('comum', 'fii')", name=op.f("ck_tax_opening_losses__pool_valid")
        ),
        sa.CheckConstraint("amount >= 0", name=op.f("ck_tax_opening_losses__amount_not_negative")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_tax_opening_losses__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "pool", name=op.f("pk_tax_opening_losses")),
    )


def downgrade() -> None:
    op.drop_table("tax_opening_losses")
    op.drop_column("trades", "is_settlement_date")
