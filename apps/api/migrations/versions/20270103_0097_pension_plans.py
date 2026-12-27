"""holdings: private pension plan (PGBL or VGBL) and its tax regime

Revision ID: 0097
Revises: 0096
Create Date: 2027-01-03 12:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0097"
down_revision: str | None = "0096"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECKS = {
    "ck_holdings_pension_plan_valid": "pension_plan IN ('pgbl', 'vgbl')",
    "ck_holdings_pension_regime_valid": "pension_regime IN ('progressive', 'regressive')",
    "ck_holdings_pension_regime_needs_plan": "pension_regime IS NULL OR pension_plan IS NOT NULL",
    "ck_holdings_pension_is_fund": (
        "pension_plan IS NULL OR (currency = 'BRL' AND asset_class = 'fundos')"
    ),
}


def upgrade() -> None:
    op.add_column("holdings", sa.Column("pension_plan", sa.String(length=8), nullable=True))
    op.add_column("holdings", sa.Column("pension_regime", sa.String(length=16), nullable=True))
    for name, check in _CHECKS.items():
        op.create_check_constraint(op.f(name), "holdings", check)


def downgrade() -> None:
    for name in reversed(_CHECKS):
        op.drop_constraint(op.f(name), "holdings", type_="check")
    op.drop_column("holdings", "pension_regime")
    op.drop_column("holdings", "pension_plan")
