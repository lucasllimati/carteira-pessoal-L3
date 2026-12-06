"""per-person concentration limits

Revision ID: 0039
Revises: 0038
Create Date: 2026-12-07 09:00:00

One row per person with the limit (percent of the portfolio) above which an asset or an
asset class is flagged. Moves a browser-only preference to the server so the contribution
plan can use it. The downgrade drops the table.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0039"
down_revision: str | None = "0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "concentration_limits",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("asset_pct", sa.Numeric(5, 2), nullable=True),
        sa.Column("class_pct", sa.Numeric(5, 2), nullable=True),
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
            "asset_pct IS NULL OR asset_pct BETWEEN 1 AND 100",
            name=op.f("ck_concentration_limits__asset_pct_range"),
        ),
        sa.CheckConstraint(
            "class_pct IS NULL OR class_pct BETWEEN 1 AND 100",
            name=op.f("ck_concentration_limits__class_pct_range"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_concentration_limits__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_concentration_limits")),
    )


def downgrade() -> None:
    op.drop_table("concentration_limits")
