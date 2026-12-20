"""free-text notes per asset (the asset page)

Revision ID: 0059
Revises: 0058
Create Date: 2026-12-20 15:00:00

The asset page lets the person write why they bought an asset and what to watch. The note
lives with the asset profile (per person, like the class and the sector) and is saved on
its own route, so the bulk profile save never erases it. Plain text like the watchlist
note: the server refuses account numbers, card numbers and CPF.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0059"
down_revision: str | None = "0058"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("user_asset_profiles", sa.Column("notes", sa.String(length=1000)))


def downgrade() -> None:
    op.drop_column("user_asset_profiles", "notes")
