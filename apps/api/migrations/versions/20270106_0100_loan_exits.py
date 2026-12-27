"""shares that left without a price in the statement (loan) and did not come back in it

Revision ID: 0100
Revises: 0099
Create Date: 2027-01-06 12:00:00

A priced return without the "Empréstimo" line looks like a purchase, and it may come in
another file. The exits are kept, outside the ledger, so the issues center can ask about it.
Per portfolio and per import: undoing the import removes its exits.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0100"
down_revision: str | None = "0099"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NAME = "ck_issue_confirmations__kind_valid"
_OLD = (
    "kind IN ('price_outlier', 'value_outlier', 'income_without_position', "
    "'income_quantity_mismatch', 'round_trip'"
)


def upgrade() -> None:
    op.create_table(
        "loan_exits",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("portfolio_id", sa.Uuid(), nullable=False),
        sa.Column("import_id", sa.Uuid(), nullable=False),
        sa.Column("exit_date", sa.Date(), nullable=False),
        sa.Column("ticker", sa.String(length=12), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=28, scale=10), nullable=False),
        sa.Column("dedupe_key", sa.String(length=64), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.CheckConstraint("quantity > 0", name=op.f("ck_loan_exits__quantity_positive")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_loan_exits__user_id__users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "portfolio_id"],
            ["portfolios.user_id", "portfolios.id"],
            name=op.f("fk_loan_exits__user_id_portfolio_id__portfolios"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["portfolio_id", "import_id"],
            ["imports.portfolio_id", "imports.id"],
            name=op.f("fk_loan_exits__portfolio_id_import_id__imports"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_loan_exits")),
        sa.UniqueConstraint(
            "portfolio_id", "dedupe_key", name=op.f("uq_loan_exits__portfolio_id_dedupe_key")
        ),
    )
    op.create_index(
        op.f("ix_loan_exits__user_id_portfolio_id"), "loan_exits", ["user_id", "portfolio_id"]
    )
    op.create_index(op.f("ix_loan_exits__import_id"), "loan_exits", ["import_id"])
    op.drop_constraint(op.f(_NAME), "issue_confirmations", type_="check")
    op.create_check_constraint(op.f(_NAME), "issue_confirmations", f"{_OLD}, 'loan_return')")


def downgrade() -> None:
    op.execute("DELETE FROM issue_confirmations WHERE kind = 'loan_return'")
    op.drop_constraint(op.f(_NAME), "issue_confirmations", type_="check")
    op.create_check_constraint(op.f(_NAME), "issue_confirmations", f"{_OLD})")
    op.drop_table("loan_exits")
