"""per-person rebalance reminder

Revision ID: 0071
Revises: 0068
Create Date: 2026-12-25 02:00:00

One row per person with the distance from the class targets (percentage points) and the
interval in months that trigger a reminder, plus the day of the last review. Numbers 0069
and 0070 are reserved by another branch: the chain follows the merge order, not the number.
The downgrade drops the table.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0071"
down_revision: str | None = "0068"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "rebalance_reminders",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("distance_points", sa.Numeric(5, 2), nullable=True),
        sa.Column("every_months", sa.SmallInteger(), nullable=True),
        sa.Column("reviewed_on", sa.Date(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "distance_points IS NULL OR distance_points BETWEEN 1 AND 50",
            name=op.f("ck_rebalance_reminders__distance_points_range"),
        ),
        sa.CheckConstraint(
            "every_months IS NULL OR every_months BETWEEN 1 AND 24",
            name=op.f("ck_rebalance_reminders__every_months_range"),
        ),
        sa.CheckConstraint(
            "every_months IS NULL OR reviewed_on IS NOT NULL",
            name=op.f("ck_rebalance_reminders__interval_has_start"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_rebalance_reminders__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_rebalance_reminders")),
    )


def downgrade() -> None:
    op.drop_table("rebalance_reminders")
