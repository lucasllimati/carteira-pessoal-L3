"""conversions between reais and dollars

Revision ID: 0108
Revises: 0107
Create Date: 2027-01-14 12:00:00

What the broker receipt says: all that left the bank (or arrived in it), the tax, the fee and the
dollars. The balance and what the conversion cost over the official rate are computed on reading.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0108"
down_revision: str | None = "0107"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "dollar_conversions"


def _money(name: str) -> sa.Column[object]:
    return sa.Column(name, sa.Numeric(precision=20, scale=2), nullable=False)


def _stamp(name: str) -> sa.Column[object]:
    return sa.Column(
        name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    op.create_table(
        _TABLE,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("portfolio_id", sa.Uuid(), nullable=False),
        sa.Column("converted_on", sa.Date(), nullable=False),
        sa.Column("side", sa.String(length=4), nullable=False),
        _money("brl"),
        _money("usd"),
        _money("iof"),
        _money("fee"),
        sa.Column("institution", sa.String(length=80), nullable=True),
        sa.Column("entry_id", sa.Uuid(), nullable=True),
        _stamp("created_at"),
        _stamp("updated_at"),
        sa.CheckConstraint("side IN ('buy', 'sell')", name=op.f(f"ck_{_TABLE}__side_valid")),
        sa.CheckConstraint("brl > 0 AND usd > 0", name=op.f(f"ck_{_TABLE}__amounts_positive")),
        sa.CheckConstraint("iof >= 0 AND fee >= 0", name=op.f(f"ck_{_TABLE}__costs_not_negative")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f(f"fk_{_TABLE}__user_id__users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "portfolio_id"],
            ["portfolios.user_id", "portfolios.id"],
            name=op.f(f"fk_{_TABLE}__user_id_portfolio_id__portfolios"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "entry_id"],
            ["finance_transactions.user_id", "finance_transactions.id"],
            name=op.f(f"fk_{_TABLE}__user_id_entry_id__finance_transactions"),
            ondelete="SET NULL (entry_id)",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{_TABLE}")),
        sa.UniqueConstraint("entry_id", name=op.f(f"uq_{_TABLE}__entry_id")),
    )
    op.create_index(op.f(f"ix_{_TABLE}__user_id_portfolio_id"), _TABLE, ["user_id", "portfolio_id"])


def downgrade() -> None:
    op.drop_table(_TABLE)
