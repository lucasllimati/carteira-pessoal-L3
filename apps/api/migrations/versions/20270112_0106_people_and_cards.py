"""who paid each reimbursement, default splits and the invoice total seen at the bank

Revision ID: 0106
Revises: 0105
Create Date: 2027-01-12 12:00:00

A reimbursement now keeps the (encrypted) name of who paid it, so a person's statement survives
the reminder. A split rule divides new expenses of a store or a card. An invoice check is the
total the bank shows; whether it matches is always derived.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0106"
down_revision: str | None = "0105"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECKS = "finance_invoice_checks"
_SPLITS = "finance_split_rules"


def _common() -> list[sa.Column[object]]:
    now = sa.func.now()
    return [
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=now, nullable=False),
    ]


def _keys(table: str) -> list[sa.Constraint]:
    return [
        sa.PrimaryKeyConstraint("id", name=op.f(f"pk_{table}")),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f(f"fk_{table}__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "account_id"],
            ["finance_accounts.user_id", "finance_accounts.id"],
            name=op.f(f"fk_{table}__user_id_account_id__finance_accounts"),
            ondelete="CASCADE",
        ),
    ]


def upgrade() -> None:
    op.add_column("finance_reimbursements", sa.Column("who", sa.LargeBinary(), nullable=True))
    op.create_table(
        _CHECKS,
        *_common(),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("month", sa.Date(), nullable=False),
        sa.Column("total", sa.Numeric(20, 2), nullable=False),
        *_keys(_CHECKS),
        sa.UniqueConstraint("account_id", "month", name=op.f(f"uq_{_CHECKS}__account_id_month")),
        sa.CheckConstraint(
            "EXTRACT(DAY FROM month) = 1", name=op.f(f"ck_{_CHECKS}__month_first_day")
        ),
    )
    op.create_index(op.f(f"ix_{_CHECKS}__user_id_month"), _CHECKS, ["user_id", "month"])
    op.create_table(
        _SPLITS,
        *_common(),
        sa.Column("who", sa.LargeBinary(), nullable=False),
        sa.Column("pattern", sa.LargeBinary(), nullable=True),
        sa.Column("account_id", sa.Uuid(), nullable=True),
        sa.Column("own_pct", sa.Numeric(5, 2), nullable=False),
        *_keys(_SPLITS),
        sa.CheckConstraint(
            "own_pct >= 0 AND own_pct < 100", name=op.f(f"ck_{_SPLITS}__own_pct_range")
        ),
        sa.CheckConstraint(
            "pattern IS NOT NULL OR account_id IS NOT NULL",
            name=op.f(f"ck_{_SPLITS}__store_or_card"),
        ),
    )
    op.create_index(op.f(f"ix_{_SPLITS}__user_id"), _SPLITS, ["user_id"])


def downgrade() -> None:
    op.drop_table(_SPLITS)
    op.drop_table(_CHECKS)
    op.drop_column("finance_reimbursements", "who")
