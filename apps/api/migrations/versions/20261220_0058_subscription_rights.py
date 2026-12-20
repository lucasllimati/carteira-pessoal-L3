"""subscription rights and receipts moves (outside the ledger)

Revision ID: 0058
Revises: 0057
Create Date: 2026-12-20 12:00:00

ADR 0030: the B3 Movimentação lines of subscription rights (HGLG12, ABCB1) and receipts
(HGLG13, ABCB9) used to be skipped. They now become moves in `subscription_rights`, per
portfolio and import (undoing the import deletes them), only to show how many the person
holds. They never enter positions, average cost, allocation or tax.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0058"
down_revision: str | None = "0057"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

KINDS = "('received', 'bought', 'sold', 'exercised', 'lapsed', 'receipt', 'converted')"


def upgrade() -> None:
    op.create_table(
        "subscription_rights",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("portfolio_id", sa.Uuid(), nullable=False),
        sa.Column("import_id", sa.Uuid(), nullable=False),
        sa.Column("move_date", sa.Date(), nullable=False),
        sa.Column("ticker", sa.String(length=12), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=28, scale=10), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=20, scale=8), nullable=True),
        sa.Column("dedupe_key", sa.String(length=64), nullable=False),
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
        sa.CheckConstraint(f"kind IN {KINDS}", name=op.f("ck_subscription_rights__kind_valid")),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_subscription_rights__quantity_positive")),
        sa.CheckConstraint(
            "unit_price IS NULL OR unit_price > 0",
            name=op.f("ck_subscription_rights__unit_price_positive"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_subscription_rights__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "portfolio_id"],
            ["portfolios.user_id", "portfolios.id"],
            name=op.f("fk_subscription_rights__user_id_portfolio_id__portfolios"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["portfolio_id", "import_id"],
            ["imports.portfolio_id", "imports.id"],
            name=op.f("fk_subscription_rights__portfolio_id_import_id__imports"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_subscription_rights")),
        sa.UniqueConstraint(
            "portfolio_id", "dedupe_key", name=op.f("uq_subscription_rights__portfolio_id_dedupe_key")
        ),
    )
    op.create_index(
        op.f("ix_subscription_rights__user_id_portfolio_id_move_date"),
        "subscription_rights",
        ["user_id", "portfolio_id", "move_date"],
    )
    op.create_index(
        op.f("ix_subscription_rights__import_id"), "subscription_rights", ["import_id"]
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_subscription_rights__import_id"), table_name="subscription_rights")
    op.drop_index(
        op.f("ix_subscription_rights__user_id_portfolio_id_move_date"),
        table_name="subscription_rights",
    )
    op.drop_table("subscription_rights")
