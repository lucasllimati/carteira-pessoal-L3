"""income per share

Revision ID: 0047
Revises: 0046
Create Date: 2026-12-14 22:00:00

`income_events.per_share` (ADR 0023): a hand-entered income can keep its value per
share. The amount is then per share times the position at the end of the ex-date, and
it is redone whenever the asset's ledger changes. Only manual rows with an ex-date and
a quantity may have it (check). Nullable and without default: existing rows stay as they
are (fixed totals). The downgrade drops the check and the column, keeping the amounts.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0047"
down_revision: str | None = "0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAME = "ck_income_events__per_share_manual"


def upgrade() -> None:
    op.add_column("income_events", sa.Column("per_share", sa.Numeric(20, 10), nullable=True))
    op.create_check_constraint(
        op.f(NAME),
        "income_events",
        "per_share IS NULL OR (per_share > 0 AND origin = 'manual' "
        "AND ex_date IS NOT NULL AND quantity IS NOT NULL)",
    )


def downgrade() -> None:
    op.drop_constraint(op.f(NAME), "income_events", type_="check")
    op.drop_column("income_events", "per_share")
