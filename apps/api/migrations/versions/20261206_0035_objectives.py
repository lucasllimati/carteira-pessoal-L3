"""named objectives with a target and an optional month

Revision ID: 0035
Revises: 0034
Create Date: 2026-12-06 10:00:00

One row per objective of a person, optionally linked to one finance account (the link is
cleared if the account is removed). The downgrade drops the table.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0035"
down_revision: str | None = "0034"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "objectives",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("target", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("saved", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("target_month", sa.Date(), nullable=True),
        sa.Column("account_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("target > 0", name=op.f("ck_objectives__target_positive")),
        sa.CheckConstraint("saved >= 0", name=op.f("ck_objectives__saved_not_negative")),
        sa.CheckConstraint(
            "target_month IS NULL OR EXTRACT(DAY FROM target_month) = 1",
            name=op.f("ck_objectives__target_month_first_day"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_objectives__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "account_id"],
            ["finance_accounts.user_id", "finance_accounts.id"],
            name=op.f("fk_objectives__user_id__finance_accounts"),
            ondelete="SET NULL (account_id)",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_objectives")),
    )
    op.create_index(op.f("ix_objectives__user_id"), "objectives", ["user_id"])


def downgrade() -> None:
    op.drop_table("objectives")
