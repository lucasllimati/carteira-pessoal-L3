"""structured indexer and Tesouro bond link on holdings

Revision ID: 0040
Revises: 0039
Create Date: 2026-12-08 09:00:00

Optional columns the person fills in (ADR 0020): the indexer (prefixed % a.a., % of CDI
or IPCA + % a.a.) used for the gross curve projection, and the Tesouro Direto bond type
plus quantity used to value the holding at the public redemption price. Existing rows
keep NULL (nothing to backfill: `rate_label` stays free text). The downgrade drops them.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0040"
down_revision: str | None = "0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_BONDS = (
    "('selic', 'prefixado', 'prefixado_juros', 'ipca', 'ipca_juros', 'igpm_juros', "
    "'renda_mais', 'educa_mais')"
)
_CHECKS = {
    "index_kind_valid": "index_kind IN ('prefixed', 'cdi', 'ipca')",
    "index_pair": "(index_kind IS NULL) = (index_rate IS NULL)",
    "index_rate_range": "index_rate IS NULL OR (index_rate >= 0 AND index_rate <= 300)",
    "treasury_bond_valid": f"treasury_bond IN {_BONDS}",
    "treasury_pair": "(treasury_bond IS NULL) = (treasury_quantity IS NULL)",
    "treasury_quantity_positive": "treasury_quantity IS NULL OR treasury_quantity > 0",
    "treasury_needs_maturity": "treasury_bond IS NULL OR maturity_date IS NOT NULL",
}


def upgrade() -> None:
    op.add_column("holdings", sa.Column("index_kind", sa.String(length=16), nullable=True))
    op.add_column("holdings", sa.Column("index_rate", sa.Numeric(9, 4), nullable=True))
    op.add_column("holdings", sa.Column("treasury_bond", sa.String(length=24), nullable=True))
    op.add_column("holdings", sa.Column("treasury_quantity", sa.Numeric(28, 10), nullable=True))
    for name, condition in _CHECKS.items():
        op.create_check_constraint(op.f(f"ck_holdings__{name}"), "holdings", condition)


def downgrade() -> None:
    for name in reversed(_CHECKS):
        op.drop_constraint(op.f(f"ck_holdings__{name}"), "holdings", type_="check")
    op.drop_column("holdings", "treasury_quantity")
    op.drop_column("holdings", "treasury_bond")
    op.drop_column("holdings", "index_rate")
    op.drop_column("holdings", "index_kind")
