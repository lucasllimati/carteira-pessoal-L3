"""asset profiles: administrator (funds), filled from the CVM open data or typed

Revision ID: 0017
Revises: 0016
Create Date: 2026-11-28 22:30:00

ADR 0012: the FII manager and administrator come from the CVM open data (fund registry);
the person can type or change them. A separate revision because 0016 already ran on the
owner's machine.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0017"
down_revision: str | None = "0016"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "user_asset_profiles", sa.Column("administrator", sa.String(length=80), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("user_asset_profiles", "administrator")
