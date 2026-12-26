"""income reimbursement: money the borrower of lent shares passed on, not the company

Revision ID: 0083
Revises: 0082
Create Date: 2026-12-26 21:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0083"
down_revision: str | None = "0082"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "income_events",
        sa.Column("reimbursement", sa.Boolean(), server_default=sa.false(), nullable=False),
    )


def downgrade() -> None:
    op.drop_column("income_events", "reimbursement")
