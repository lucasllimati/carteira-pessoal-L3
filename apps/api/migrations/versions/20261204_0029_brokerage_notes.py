"""brokerage notes applied to trades

Revision ID: 0029
Revises: 0028
Create Date: 2026-12-04 23:50:00

The notes a person applied to a portfolio and what each one changed in a trade (fees and,
for settlement-dated rows, the trade date), so it can be undone. The PDF is not stored.
The downgrade drops both tables; fees already written to trades stay.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0029"
down_revision: str | None = "0028"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def _owner(table: str) -> list[sa.ForeignKeyConstraint]:
    return [
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f(f"fk_{table}__user_id__users"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "portfolio_id"],
            ["portfolios.user_id", "portfolios.id"],
            name=op.f(f"fk_{table}__user_id_portfolio_id__portfolios"),
            ondelete="CASCADE",
        ),
    ]


def upgrade() -> None:
    op.create_unique_constraint(
        op.f("uq_trades__portfolio_id_id"), "trades", ["portfolio_id", "id"]
    )
    op.create_table(
        "brokerage_notes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("portfolio_id", sa.Uuid(), nullable=False),
        sa.Column("number", sa.String(length=15), nullable=False),
        sa.Column("trade_date", sa.Date(), nullable=False),
        sa.Column("settlement_date", sa.Date(), nullable=False),
        sa.Column("costs", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("withheld", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("file_sha256", sa.String(length=64), nullable=False),
        sa.Column("dedupe_key", sa.String(length=64), nullable=False),
        *_timestamps(),
        sa.CheckConstraint("costs >= 0", name=op.f("ck_brokerage_notes__costs_not_negative")),
        sa.CheckConstraint("withheld >= 0", name=op.f("ck_brokerage_notes__withheld_not_negative")),
        *_owner("brokerage_notes"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_brokerage_notes")),
        sa.UniqueConstraint(
            "portfolio_id", "dedupe_key", name=op.f("uq_brokerage_notes__portfolio_id_dedupe_key")
        ),
        sa.UniqueConstraint("portfolio_id", "id", name=op.f("uq_brokerage_notes__portfolio_id_id")),
    )
    op.create_index(
        op.f("ix_brokerage_notes__user_id_portfolio_id"),
        "brokerage_notes",
        ["user_id", "portfolio_id"],
    )
    op.create_table(
        "brokerage_note_fees",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("portfolio_id", sa.Uuid(), nullable=False),
        sa.Column("note_id", sa.Uuid(), nullable=False),
        sa.Column("trade_id", sa.Uuid(), nullable=False),
        sa.Column("previous_fees", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("applied_fees", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("previous_date", sa.Date(), nullable=False),
        sa.Column("applied_date", sa.Date(), nullable=False),
        sa.Column("previous_is_settlement", sa.Boolean(), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "previous_fees >= 0", name=op.f("ck_brokerage_note_fees__previous_fees_not_negative")
        ),
        sa.CheckConstraint(
            "applied_fees >= 0", name=op.f("ck_brokerage_note_fees__applied_fees_not_negative")
        ),
        *_owner("brokerage_note_fees"),
        sa.ForeignKeyConstraint(
            ["portfolio_id", "note_id"],
            ["brokerage_notes.portfolio_id", "brokerage_notes.id"],
            name=op.f("fk_brokerage_note_fees__portfolio_id_note_id__brokerage_notes"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["portfolio_id", "trade_id"],
            ["trades.portfolio_id", "trades.id"],
            name=op.f("fk_brokerage_note_fees__portfolio_id_trade_id__trades"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_brokerage_note_fees")),
        sa.UniqueConstraint("trade_id", name=op.f("uq_brokerage_note_fees__trade_id")),
    )
    op.create_index(
        op.f("ix_brokerage_note_fees__user_id_portfolio_id_note_id"),
        "brokerage_note_fees",
        ["user_id", "portfolio_id", "note_id"],
    )


def downgrade() -> None:
    op.drop_table("brokerage_note_fees")
    op.drop_table("brokerage_notes")
    op.drop_constraint(op.f("uq_trades__portfolio_id_id"), "trades", type_="unique")
