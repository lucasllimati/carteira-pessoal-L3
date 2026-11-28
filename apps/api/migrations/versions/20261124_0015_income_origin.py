"""income origin: manual, import or auto (estimated from the B3 announcement), gross and
the dismissed estimates

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-24 12:00:00

Automatic income (ADR 0011) is estimated from the public B3 announcement and the ledger
position at the record date; the file brings the real value later and replaces it.
Existing rows get `import` when they came from a file and `manual` otherwise.
`income_auto_dismissals` keeps the key of each estimate the person deleted, so the next
lookup does not bring it back. Downgrade deletes the estimates first: without `origin`
they would look like real income (also in the IRPF report).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "income_events",
        sa.Column("origin", sa.String(length=8), server_default="manual", nullable=False),
    )
    op.add_column("income_events", sa.Column("gross_amount", sa.Numeric(precision=20, scale=2)))
    op.execute("UPDATE income_events SET origin = 'import' WHERE import_id IS NOT NULL")
    op.create_check_constraint(
        op.f("ck_income_events__origin_valid"),
        "income_events",
        "origin IN ('manual', 'import', 'auto')",
    )
    op.create_check_constraint(
        op.f("ck_income_events__gross_not_below"),
        "income_events",
        "gross_amount IS NULL OR gross_amount >= amount",
    )
    op.create_table(
        "income_auto_dismissals",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("portfolio_id", sa.Uuid(), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_income_auto_dismissals__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "portfolio_id"],
            ["portfolios.user_id", "portfolios.id"],
            name=op.f("fk_income_auto_dismissals__user_id__portfolios"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_income_auto_dismissals")),
        sa.UniqueConstraint(
            "portfolio_id",
            "dedupe_key",
            name=op.f("uq_income_auto_dismissals__portfolio_id_dedupe_key"),
        ),
    )
    op.create_index(
        op.f("ix_income_auto_dismissals__user_id"), "income_auto_dismissals", ["user_id"]
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_income_auto_dismissals__user_id"), table_name="income_auto_dismissals")
    op.drop_table("income_auto_dismissals")
    op.execute("DELETE FROM income_events WHERE origin = 'auto'")
    op.drop_constraint(op.f("ck_income_events__gross_not_below"), "income_events", type_="check")
    op.drop_constraint(op.f("ck_income_events__origin_valid"), "income_events", type_="check")
    op.drop_column("income_events", "gross_amount")
    op.drop_column("income_events", "origin")
