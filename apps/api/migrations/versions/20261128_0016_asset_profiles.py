"""asset profiles: sector, segment, manager, administrator and chosen region per person

Revision ID: 0016
Revises: 0015
Create Date: 2026-11-28 18:00:00

For the portfolio distribution charts (plan 2026-11-28-asset-distribution): sector and
segment suggested by the public B3 pages (ADR 0012) or typed, manager typed, region
nullable (null = automatic from class and currency). Per person, like the chosen class.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0016"
down_revision: str | None = "0015"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "user_asset_profiles",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("ticker", sa.String(length=12), nullable=False),
        sa.Column("sector", sa.String(length=60), nullable=True),
        sa.Column("segment", sa.String(length=60), nullable=True),
        sa.Column("manager", sa.String(length=80), nullable=True),
        sa.Column("administrator", sa.String(length=80), nullable=True),
        sa.Column("region", sa.String(length=13), nullable=True),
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
            "region IS NULL OR region IN ('nacional', 'internacional')",
            name=op.f("ck_user_asset_profiles__region_valid"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_asset_profiles__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "ticker", name=op.f("pk_user_asset_profiles")),
    )


def downgrade() -> None:
    op.drop_table("user_asset_profiles")
