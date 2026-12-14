"""check trades.currency

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-14 16:00:00

`trades.currency` was the only currency column without the `IN ('BRL', 'USD')` check
(data-engineer review DE-9). Added `NOT VALID` and then validated, so the table is
only scanned by the validation, without blocking writes for the whole scan. The app
only writes BRL or USD, so existing rows pass. The downgrade drops the check.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0046"
down_revision: str | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NAME = "ck_trades__currency_valid"


def upgrade() -> None:
    op.execute(
        f"ALTER TABLE trades ADD CONSTRAINT {NAME} CHECK (currency IN ('BRL', 'USD')) NOT VALID"
    )
    op.execute(f"ALTER TABLE trades VALIDATE CONSTRAINT {NAME}")


def downgrade() -> None:
    op.drop_constraint(op.f(NAME), "trades", type_="check")
