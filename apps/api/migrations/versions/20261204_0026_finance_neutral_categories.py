"""finance: categories left out of income and spending totals

Revision ID: 0026
Revises: 0025
Create Date: 2026-12-04 18:00:00

`finance_categories.is_neutral`: money moved to investments is neither spending nor
income. Off for every existing category (the person turns it on). Downgrade drops the
column.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0026"
down_revision: str | None = "0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "finance_categories",
        sa.Column("is_neutral", sa.Boolean(), server_default=sa.text("false"), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("finance_categories", "is_neutral")
