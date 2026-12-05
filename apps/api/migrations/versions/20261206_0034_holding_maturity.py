"""maturity date and agreed rate of holdings

Revision ID: 0034
Revises: 0033
Create Date: 2026-12-06 09:00:00

Two optional columns the person fills in. The downgrade drops them.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0034"
down_revision: str | None = "0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("holdings", sa.Column("maturity_date", sa.Date(), nullable=True))
    op.add_column("holdings", sa.Column("rate_label", sa.String(length=40), nullable=True))


def downgrade() -> None:
    op.drop_column("holdings", "rate_label")
    op.drop_column("holdings", "maturity_date")
