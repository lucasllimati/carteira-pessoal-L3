"""budget groups by a percentage of the month income (AUVP style)

Revision ID: 0061
Revises: 0060
Create Date: 2026-12-21 14:00:00

The person creates groups (name and percentage of the month income) and puts expense
categories in them, at most one group per category. Per person, like the rest of the
finance hub; deleting the group, the category or the person deletes the links.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0061"
down_revision: str | None = "0060"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _stamps() -> list[sa.Column[object]]:
    return [
        sa.Column(
            name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        )
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    op.create_table(
        "finance_budget_groups",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=40), nullable=False),
        sa.Column("percent", sa.Numeric(precision=5, scale=2), nullable=False),
        *_stamps(),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 40",
            name=op.f("ck_finance_budget_groups__name_length"),
        ),
        sa.CheckConstraint(
            "percent > 0 AND percent <= 100",
            name=op.f("ck_finance_budget_groups__percent_range"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_budget_groups__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_budget_groups")),
        sa.UniqueConstraint("user_id", "id", name=op.f("uq_finance_budget_groups__user_id_id")),
        sa.UniqueConstraint(
            "user_id", "name", name=op.f("uq_finance_budget_groups__user_id_name")
        ),
    )
    op.create_index(
        op.f("ix_finance_budget_groups__user_id"), "finance_budget_groups", ["user_id"]
    )
    op.create_table(
        "finance_budget_group_members",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("group_id", sa.Uuid(), nullable=False),
        sa.Column("category_id", sa.Uuid(), nullable=False),
        *_stamps(),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_finance_budget_group_members__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "group_id"],
            ["finance_budget_groups.user_id", "finance_budget_groups.id"],
            name=op.f("fk_finance_budget_group_members__user_id__finance_budget_groups"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "category_id"],
            ["finance_categories.user_id", "finance_categories.id"],
            name=op.f("fk_finance_budget_group_members__user_id__finance_categories"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_finance_budget_group_members")),
        sa.UniqueConstraint(
            "user_id",
            "category_id",
            name=op.f("uq_finance_budget_group_members__user_id_category_id"),
        ),
    )
    op.create_index(
        op.f("ix_finance_budget_group_members__group_id"),
        "finance_budget_group_members",
        ["group_id"],
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_finance_budget_group_members__group_id"),
        table_name="finance_budget_group_members",
    )
    op.drop_table("finance_budget_group_members")
    op.drop_index(op.f("ix_finance_budget_groups__user_id"), table_name="finance_budget_groups")
    op.drop_table("finance_budget_groups")
