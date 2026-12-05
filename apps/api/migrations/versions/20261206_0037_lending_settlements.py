"""share lending settlements read from brokerage notes

Revision ID: 0037
Revises: 0036
Create Date: 2026-12-06 12:00:00

One row per contract settlement of a lending note, per portfolio. The downgrade drops the
table.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0037"
down_revision: str | None = "0036"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "lending_settlements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("portfolio_id", sa.Uuid(), nullable=False),
        sa.Column("note_number", sa.String(length=15), nullable=False),
        sa.Column("contract_ref", sa.String(length=64), nullable=False),
        sa.Column("dedupe_key", sa.String(length=64), nullable=False),
        sa.Column("lender", sa.Boolean(), nullable=False),
        sa.Column("ticker", sa.String(length=12), nullable=False),
        sa.Column("opened_on", sa.Date(), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=False),
        sa.Column("settled_on", sa.Date(), nullable=False),
        sa.Column("rate", sa.Numeric(precision=10, scale=6), nullable=False),
        sa.Column("quantity_original", sa.BigInteger(), nullable=False),
        sa.Column("quantity_settled", sa.BigInteger(), nullable=False),
        sa.Column("quantity_open", sa.BigInteger(), nullable=False),
        sa.Column("contract_value", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("settlement_value", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("gross", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("emoluments", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("withheld", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("execution", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("clearing", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("broker_tax", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("net", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "quantity_original >= 0 AND quantity_settled >= 0 AND quantity_open >= 0",
            name=op.f("ck_lending_settlements__quantities_not_negative"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_lending_settlements__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "portfolio_id"],
            ["portfolios.user_id", "portfolios.id"],
            name=op.f("fk_lending_settlements__user_id__portfolios"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_lending_settlements")),
        sa.UniqueConstraint(
            "portfolio_id", "dedupe_key", name=op.f("uq_lending_settlements__portfolio_id_dedupe_key")
        ),
    )
    op.create_index(
        op.f("ix_lending_settlements__user_id_portfolio_id"),
        "lending_settlements",
        ["user_id", "portfolio_id"],
    )


def downgrade() -> None:
    op.drop_table("lending_settlements")
