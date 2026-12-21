"""alerts the person checked and confirmed on the issues center

Revision ID: 0060
Revises: 0059
Create Date: 2026-12-21 10:00:00

A value or price far from the usual, or an income that does not match the portfolio, may
be right (the brokerage note says so). The person confirms it and the alert goes away
until the trade or the income changes: the row keeps the alert kind, the trade or income
id and a fingerprint of the alert (date, value, quantity). Per portfolio, like the rest
of the ledger.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0060"
down_revision: str | None = "0059"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "issue_confirmations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("portfolio_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("ref_id", sa.Uuid(), nullable=False),
        sa.Column("fingerprint", sa.String(length=200), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint(
            "kind IN ('price_outlier', 'value_outlier', 'income_without_position', "
            "'income_quantity_mismatch')",
            name=op.f("ck_issue_confirmations__kind_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_issue_confirmations__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "portfolio_id"],
            ["portfolios.user_id", "portfolios.id"],
            name=op.f("fk_issue_confirmations__user_id__portfolios"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_issue_confirmations")),
        sa.UniqueConstraint(
            "portfolio_id",
            "kind",
            "ref_id",
            name=op.f("uq_issue_confirmations__portfolio_id_kind_ref_id"),
        ),
    )
    op.create_index(
        op.f("ix_issue_confirmations__user_id"), "issue_confirmations", ["user_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_issue_confirmations__user_id"), table_name="issue_confirmations")
    op.drop_table("issue_confirmations")
