"""estimated dividends in dollars net of the US withholding

Revision ID: 0066
Revises: 0065
Create Date: 2026-12-24 21:00:00

Income estimated from the Yahoo history (`origin = 'auto'` with `per_share`) in dollars was
stored gross. The app now stores what reaches the account: gross minus the 30% the US
withholds from non-residents (26 U.S.C. 871(a) and 1441(a)), with the gross in
`gross_amount`. Only estimates change; what the person typed or imported stays. The
downgrade puts the gross back in `amount`.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0066"
down_revision: str | None = "0065"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# 30% in cents, half to even like the app (`net_of`): Postgres rounds half away from zero, so
# an exact tie on an even cent takes one cent back.
_WITHHELD = (
    "(round(amount * 0.30, 2) - CASE WHEN mod(amount * 30, 1) = 0.5 "
    "AND mod(floor(amount * 30), 2) = 0 THEN 0.01 ELSE 0 END)"
)
_ESTIMATES = "origin = 'auto' AND per_share IS NOT NULL AND currency = 'USD'"


def upgrade() -> None:
    op.execute(
        f"UPDATE income_events SET gross_amount = amount, amount = amount - {_WITHHELD} "  # noqa: S608
        f"WHERE {_ESTIMATES} AND gross_amount IS NULL"  # noqa: S608 - constante do arquivo
    )


def downgrade() -> None:
    op.execute(
        "UPDATE income_events SET amount = gross_amount, gross_amount = NULL "
        f"WHERE {_ESTIMATES} AND gross_amount IS NOT NULL"  # noqa: S608 - constante do arquivo
    )
