"""tags and reconciliation mark on finance transactions

Revision ID: 0036
Revises: 0035
Create Date: 2026-12-06 11:00:00

Two columns with defaults. The downgrade drops them.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0036"
down_revision: str | None = "0035"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE = "finance_transactions"


def upgrade() -> None:
    op.add_column(
        _TABLE,
        sa.Column("tags", postgresql.ARRAY(sa.String(length=24)), server_default="{}", nullable=False),
    )
    op.add_column(
        _TABLE, sa.Column("reconciled", sa.Boolean(), server_default="false", nullable=False)
    )


def downgrade() -> None:
    op.drop_column(_TABLE, "reconciled")
    op.drop_column(_TABLE, "tags")
