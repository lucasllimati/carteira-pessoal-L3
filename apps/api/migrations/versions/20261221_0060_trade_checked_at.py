"""when the person checked an unusual trade against the brokerage note

Revision ID: 0060
Revises: 0059
Create Date: 2026-12-21 10:00:00

A trade whose price or value looks unusual raises an alert in the issues list. When the
person checks it on the brokerage note and it is right, "Confirmar" stores the moment here
and the alert goes away. It counts only while updated_at is not later: any change to the
trade afterwards (edit, brokerage note, date from another source, ticker change) brings
the alert back.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0060"
down_revision: str | None = "0059"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("trades", sa.Column("checked_at", sa.DateTime(timezone=True)))


def downgrade() -> None:
    op.drop_column("trades", "checked_at")
