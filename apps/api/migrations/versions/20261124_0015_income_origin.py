"""income origin: manual, import or auto (estimated from the B3 announcement), and gross

Revision ID: 0015
Revises: 0014
Create Date: 2026-11-24 12:00:00

Automatic income (ADR 0011) is estimated from the public B3 announcement and the ledger
position at the record date; the file brings the real value later and replaces it.
Existing rows get `import` when they came from a file and `manual` otherwise.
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


def downgrade() -> None:
    op.drop_constraint(op.f("ck_income_events__gross_not_below"), "income_events", type_="check")
    op.drop_constraint(op.f("ck_income_events__origin_valid"), "income_events", type_="check")
    op.drop_column("income_events", "gross_amount")
    op.drop_column("income_events", "origin")
