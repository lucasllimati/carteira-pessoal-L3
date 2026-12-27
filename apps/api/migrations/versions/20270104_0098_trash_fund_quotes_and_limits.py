"""deleted_items (30-day trash), fund quotas on holdings, tag limits, FGTS and dollar notice

Revision ID: 0098
Revises: 0097
Create Date: 2027-01-04 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0098"
down_revision: str | None = "0097"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_HOLDING_CHECKS = {
    "ck_holdings__fund_cnpj_valid": "fund_cnpj ~ '^[0-9A-Z]{12}[0-9]{2}$'",
    "ck_holdings__fund_pair": "(fund_cnpj IS NULL) = (fund_quotas IS NULL)",
    "ck_holdings__fund_quotas_positive": "fund_quotas IS NULL OR fund_quotas > 0",
    "ck_holdings__fund_is_fund": (
        "fund_cnpj IS NULL OR (currency = 'BRL' AND asset_class = 'fundos')"
    ),
}


def _stamps() -> list[sa.Column[object]]:
    return [
        sa.Column(
            name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        )
        for name in ("created_at", "updated_at")
    ]


def _owner() -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE")


def upgrade() -> None:
    op.create_table(
        "deleted_items",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("portfolio_id", sa.Uuid(), nullable=True),
        sa.Column("kind", sa.String(length=12), nullable=False),
        sa.Column("rows", postgresql.JSONB(), nullable=False),
        *_stamps(),
        sa.CheckConstraint(
            "kind IN ('trade', 'income', 'holding', 'transaction')",
            name=op.f("ck_deleted_items__kind_valid"),
        ),
        _owner(),
        sa.ForeignKeyConstraint(
            ["user_id", "portfolio_id"], ["portfolios.user_id", "portfolios.id"], ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_deleted_items__user_id_created_at"), "deleted_items", ["user_id", "created_at"]
    )
    op.create_table(
        "finance_tag_limits",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("tag", sa.String(length=24), nullable=False),
        sa.Column("amount", sa.Numeric(20, 2), nullable=False),
        sa.Column("starts_on", sa.Date(), nullable=True),
        sa.Column("ends_on", sa.Date(), nullable=True),
        *_stamps(),
        sa.CheckConstraint("amount > 0", name=op.f("ck_finance_tag_limits__amount_positive")),
        sa.CheckConstraint(
            "starts_on IS NULL OR ends_on IS NULL OR starts_on <= ends_on",
            name=op.f("ck_finance_tag_limits__dates_in_order"),
        ),
        _owner(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "tag"),
    )
    op.create_table(
        "fgts_balances",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("employer", sa.String(length=60), nullable=False),
        sa.Column("on_date", sa.Date(), nullable=False),
        sa.Column("balance", sa.Numeric(20, 2), nullable=False),
        *_stamps(),
        sa.CheckConstraint("balance >= 0", name=op.f("ck_fgts_balances__balance_not_negative")),
        _owner(),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "employer", "on_date"),
    )
    op.add_column("holdings", sa.Column("fund_cnpj", sa.String(length=14), nullable=True))
    op.add_column("holdings", sa.Column("fund_quotas", sa.Numeric(28, 10), nullable=True))
    for name, check in _HOLDING_CHECKS.items():
        op.create_check_constraint(op.f(name), "holdings", check)
    op.add_column("users", sa.Column("dollar_below", sa.Numeric(10, 4), nullable=True))
    op.create_check_constraint(
        op.f("ck_users__dollar_below_positive"), "users", "dollar_below > 0"
    )


def downgrade() -> None:
    op.drop_constraint(op.f("ck_users__dollar_below_positive"), "users", type_="check")
    op.drop_column("users", "dollar_below")
    for name in reversed(_HOLDING_CHECKS):
        op.drop_constraint(op.f(name), "holdings", type_="check")
    op.drop_column("holdings", "fund_quotas")
    op.drop_column("holdings", "fund_cnpj")
    op.drop_table("fgts_balances")
    op.drop_table("finance_tag_limits")
    op.drop_table("deleted_items")
