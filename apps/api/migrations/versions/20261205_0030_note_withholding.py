"""withholding share of each sale kept with the brokerage note record

Revision ID: 0030
Revises: 0029
Create Date: 2026-12-05 12:00:00

Nullable: buys have none, and notes applied before this revision stay estimated until
applied again. The downgrade drops the column (the monthly tax goes back to estimates).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0030"
down_revision: str | None = "0029"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "brokerage_note_fees", sa.Column("withheld", sa.Numeric(precision=20, scale=2))
    )
    op.create_check_constraint(
        op.f("ck_brokerage_note_fees__withheld_not_negative"),
        "brokerage_note_fees",
        "withheld >= 0",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_brokerage_note_fees__withheld_not_negative"), "brokerage_note_fees"
    )
    op.drop_column("brokerage_note_fees", "withheld")
