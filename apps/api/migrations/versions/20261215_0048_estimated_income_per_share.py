"""estimated income per share

Revision ID: 0048
Revises: 0047
Create Date: 2026-12-15 16:00:00

ADR 0025: an income estimated from the Yahoo history (`origin = 'auto'`) also keeps its
value per share, so it follows the position like a hand-entered one. Only the check
changes; imported rows still cannot have it. The downgrade deletes those estimates (they
can be fetched again) and puts the old check back.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0048"
down_revision: str | None = "0047"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD = "ck_income_events__per_share_manual"
NEW = "ck_income_events__per_share_followed"


def upgrade() -> None:
    op.drop_constraint(op.f(OLD), "income_events", type_="check")
    op.create_check_constraint(
        op.f(NEW),
        "income_events",
        "per_share IS NULL OR (per_share > 0 AND origin IN ('manual', 'auto') "
        "AND ex_date IS NOT NULL AND quantity IS NOT NULL)",
    )


def downgrade() -> None:
    op.execute(
        sa.text("DELETE FROM income_events WHERE origin = 'auto' AND per_share IS NOT NULL")
    )
    op.drop_constraint(op.f(NEW), "income_events", type_="check")
    op.create_check_constraint(
        op.f(OLD),
        "income_events",
        "per_share IS NULL OR (per_share > 0 AND origin = 'manual' "
        "AND ex_date IS NOT NULL AND quantity IS NOT NULL)",
    )
