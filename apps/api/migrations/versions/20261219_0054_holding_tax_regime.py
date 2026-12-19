"""holding tax regime

Revision ID: 0054
Revises: 0053
Create Date: 2026-12-19 10:00:00

Optional tax regime of a fixed income holding (case rf-001): regressive table (CDB,
Tesouro), exempt (LCI, LCA, CRI, CRA, LIG issued and paid in until 2026-12-31) or flat
5% (issued from 2027, Lei 15.588/2026). Used only for the estimated net value next to the
gross curve projection. Existing rows keep NULL; the downgrade drops the column.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0054"
down_revision: str | None = "0053"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CHECKS = {
    "tax_regime_valid": "tax_regime IN ('regressive', 'exempt', 'flat')",
    "tax_regime_fixed_income": (
        "tax_regime IS NULL OR (currency = 'BRL' AND asset_class IN ('renda_fixa', 'tesouro'))"
    ),
}


def upgrade() -> None:
    op.add_column("holdings", sa.Column("tax_regime", sa.String(length=16), nullable=True))
    for name, condition in _CHECKS.items():
        op.create_check_constraint(op.f(f"ck_holdings__{name}"), "holdings", condition)


def downgrade() -> None:
    for name in reversed(_CHECKS):
        op.drop_constraint(op.f(f"ck_holdings__{name}"), "holdings", type_="check")
    op.drop_column("holdings", "tax_regime")
