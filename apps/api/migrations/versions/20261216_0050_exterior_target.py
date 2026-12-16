"""exterior target per portfolio

Revision ID: 0050
Revises: 0049
Create Date: 2026-12-16 12:00:00

Share (%) of a portfolio the person wants abroad (investments in dollars); the rest is
Brazil. Nullable: portfolios that already exist have no target.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0050"
down_revision: str | None = "0049"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHECK = "ck_portfolios__exterior_target_pct_range"


def upgrade() -> None:
    op.add_column("portfolios", sa.Column("exterior_target_pct", sa.Numeric(5, 2), nullable=True))
    op.create_check_constraint(
        op.f(CHECK),
        "portfolios",
        "exterior_target_pct IS NULL OR exterior_target_pct BETWEEN 0 AND 100",
    )


def downgrade() -> None:
    op.drop_constraint(op.f(CHECK), "portfolios", type_="check")
    op.drop_column("portfolios", "exterior_target_pct")
