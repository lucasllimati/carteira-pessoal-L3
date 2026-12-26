"""asset category: a free name the person gives to group assets in the distribution

Revision ID: 0080
Revises: 0079
Create Date: 2026-12-25 22:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0080"
down_revision: str | None = "0079"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("user_asset_profiles", sa.Column("category", sa.String(40), nullable=True))


def downgrade() -> None:
    op.drop_column("user_asset_profiles", "category")
