"""selic indexer: "Selic + rate" on holdings and the daily Selic in the rate cache

Revision ID: 0068
Revises: 0067
Create Date: 2026-12-24 21:30:00

Only widens two CHECK constraints (ADR 0020). The downgrade cannot keep what the old rules
refuse: it clears the indexer of "Selic + rate" holdings (the typed `rate_label` stays) and
drops the cached Selic, which is public data and can be fetched again.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0068"
down_revision: str | None = "0067"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _replace(table: str, name: str, condition: str) -> None:
    constraint = op.f(f"ck_{table}__{name}")
    op.drop_constraint(constraint, table, type_="check")
    op.create_check_constraint(constraint, table, condition)


def upgrade() -> None:
    _replace("holdings", "index_kind_valid", "index_kind IN ('prefixed', 'cdi', 'ipca', 'selic')")
    _replace("index_rates", "series_valid", "series IN ('cdi', 'selic')")


def downgrade() -> None:
    op.execute(
        "UPDATE holdings SET index_kind = NULL, index_rate = NULL WHERE index_kind = 'selic'"
    )
    op.execute("DELETE FROM index_rates WHERE series = 'selic'")
    _replace("holdings", "index_kind_valid", "index_kind IN ('prefixed', 'cdi', 'ipca')")
    _replace("index_rates", "series_valid", "series IN ('cdi')")
