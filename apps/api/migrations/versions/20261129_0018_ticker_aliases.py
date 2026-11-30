"""ticker aliases (old code -> new code) and the code each ledger row had before

Revision ID: 0018
Revises: 0017
Create Date: 2026-11-29 10:00:00

ADR 0013: the same security started trading under another code, 1 for 1 (TRPL4 -> ISAE4).
The alias is per person. Every trade, corporate event and income row keeps the code it
entered with in `ticker_before` when today's code is another one; today's code is always
recomputed from that original through the aliases, so adding or removing aliases in any
order is reversible. Dedupe keys are untouched (computed from the original code).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ROWS = ("trades", "corporate_events", "income_events")


def upgrade() -> None:
    op.create_table(
        "ticker_aliases",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("old_ticker", sa.String(length=12), nullable=False),
        sa.Column("new_ticker", sa.String(length=12), nullable=False),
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
            "old_ticker <> new_ticker", name=op.f("ck_ticker_aliases__different_codes")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_ticker_aliases__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "old_ticker", name=op.f("pk_ticker_aliases")),
    )
    for table in _ROWS:
        op.add_column(table, sa.Column("ticker_before", sa.String(length=12), nullable=True))


def downgrade() -> None:
    # Volta cada linha ao código que tinha antes da troca, e só então apaga a coluna.
    for table in _ROWS:
        op.execute(
            f"UPDATE {table} SET ticker = ticker_before WHERE ticker_before IS NOT NULL"  # noqa: S608
        )
        op.drop_column(table, "ticker_before")
    op.drop_table("ticker_aliases")
