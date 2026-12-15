"""share finance permission

Revision ID: 0049
Revises: 0048
Create Date: 2026-12-15 22:00:00

ADR 0026: the owner may also let the person see monthly Finanças totals. Off by default,
so shares that already exist keep showing only the portfolio.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0049"
down_revision: str | None = "0048"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "portfolio_shares",
        sa.Column("allow_finance", sa.Boolean(), server_default="false", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("portfolio_shares", "allow_finance")
