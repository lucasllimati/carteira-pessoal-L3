"""per-asset goals by quantity or value, one row per step

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-05 20:00:00

Goals a person sets for an asset of a portfolio. Progress is never stored: it comes from
the ledger and today's price. The downgrade drops the table.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0032"
down_revision: str | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "asset_goals",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("portfolio_id", sa.Uuid(), nullable=False),
        sa.Column("ticker", sa.String(length=12), nullable=False),
        sa.Column("target", sa.Numeric(precision=28, scale=10), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("kind", sa.String(length=8), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "currency IN ('BRL', 'USD')", name=op.f("ck_asset_goals__currency_valid")
        ),
        sa.CheckConstraint("kind IN ('quantity', 'value')", name=op.f("ck_asset_goals__kind_valid")),
        sa.CheckConstraint("target > 0", name=op.f("ck_asset_goals__target_positive")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_asset_goals__user_id__users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "portfolio_id"],
            ["portfolios.user_id", "portfolios.id"],
            name=op.f("fk_asset_goals__user_id_portfolio_id__portfolios"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("portfolio_id", "ticker", "target", name=op.f("pk_asset_goals")),
    )
    op.create_index(
        op.f("ix_asset_goals__user_id_portfolio_id"), "asset_goals", ["user_id", "portfolio_id"]
    )


def downgrade() -> None:
    op.drop_table("asset_goals")
