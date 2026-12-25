"""fund amortization: corporate_events accepts kind amortization

Revision ID: 0079
Revises: 0075
Create Date: 2026-12-25 21:00:00

A fund can give back part of the capital: the cost goes down and the quantity stays. The value per
share is what the person typed from the fund's notice (`unit_cost`), always present and in reais.
Only CHECKs change; no new column. The downgrade first drops the amortization rows, which the old
CHECKs would refuse.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0079"
down_revision: str | None = "0075"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_KIND = "ck_corporate_events__kind_valid"
_COST = "ck_corporate_events__unit_cost_kind"
_VALUE = "ck_corporate_events__amortization_value"
_OLD = "'split', 'reverse_split', 'bonus', 'subscription'"


def _checks(kinds: str, with_cost: str) -> None:
    op.drop_constraint(op.f(_KIND), "corporate_events", type_="check")
    op.drop_constraint(op.f(_COST), "corporate_events", type_="check")
    op.create_check_constraint(op.f(_KIND), "corporate_events", f"kind IN ({kinds})")
    op.create_check_constraint(
        op.f(_COST), "corporate_events", f"unit_cost IS NULL OR kind IN ({with_cost})"
    )


def upgrade() -> None:
    _checks(f"{_OLD}, 'amortization'", "'bonus', 'subscription', 'amortization'")
    op.create_check_constraint(
        op.f(_VALUE),
        "corporate_events",
        "kind <> 'amortization' OR (unit_cost IS NOT NULL AND unit_cost > 0"
        " AND currency = 'BRL')",
    )


def downgrade() -> None:
    op.drop_constraint(op.f(_VALUE), "corporate_events", type_="check")
    op.execute("DELETE FROM corporate_events WHERE kind = 'amortization'")
    _checks(_OLD, "'bonus', 'subscription'")
