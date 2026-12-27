"""open finance: the person's Pluggy keys and linked bank accounts

Revision ID: 0094
Revises: 0093
Create Date: 2026-12-31 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0094"
down_revision: str | None = "0093"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TX = "finance_transactions"
_ORIGIN = "ck_finance_transactions__origin_valid"


def _stamps() -> list[sa.Column[object]]:
    return [
        sa.Column(
            name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        )
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    op.create_table(
        "finance_bank_access",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.LargeBinary(), nullable=False),
        sa.Column("client_secret", sa.LargeBinary(), nullable=False),
        *_stamps(),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_bank_access__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_finance_bank_access")),
    )
    op.create_table(
        "finance_bank_links",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("account_id", sa.Uuid(), nullable=False),
        sa.Column("item_id", sa.LargeBinary(), nullable=False),
        sa.Column("external_id", sa.LargeBinary(), nullable=False),
        sa.Column("external_mac", sa.String(length=64), nullable=False),
        sa.Column("bank", sa.String(length=60), nullable=False),
        sa.Column("since", sa.Date(), nullable=False),
        sa.Column("status", sa.String(length=6), server_default="ok", nullable=False),
        sa.Column("synced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("tried_at", sa.DateTime(timezone=True), nullable=False),
        *_stamps(),
        sa.CheckConstraint(
            "status IN ('ok', 'renew', 'failed')",
            name=op.f("ck_finance_bank_links__status_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_bank_links__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "account_id"],
            ["finance_accounts.user_id", "finance_accounts.id"],
            name=op.f("fk_finance_bank_links__user_id_account_id__finance_accounts"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_bank_links")),
        sa.UniqueConstraint(
            "user_id", "account_id", name=op.f("uq_finance_bank_links__user_id_account_id")
        ),
        sa.UniqueConstraint(
            "user_id", "external_mac", name=op.f("uq_finance_bank_links__user_id_external_mac")
        ),
    )
    op.drop_constraint(op.f(_ORIGIN), _TX, type_="check")
    op.create_check_constraint(
        op.f(_ORIGIN), _TX, "origin IN ('manual', 'ofx', 'table', 'bank')"
    )


def downgrade() -> None:
    # O que veio do banco continua na conta, como se tivesse vindo de um extrato.
    op.execute(f"UPDATE {_TX} SET origin = 'ofx' WHERE origin = 'bank'")
    op.drop_constraint(op.f(_ORIGIN), _TX, type_="check")
    op.create_check_constraint(op.f(_ORIGIN), _TX, "origin IN ('manual', 'ofx', 'table')")
    op.drop_table("finance_bank_links")
    op.drop_table("finance_bank_access")
