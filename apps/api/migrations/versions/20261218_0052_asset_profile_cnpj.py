"""asset profile cnpj

Revision ID: 0052
Revises: 0051
Create Date: 2026-12-18 18:00:00

CNPJ and legal name of the company or fund behind each asset, for the per-asset IRPF sheet.
Public data (not personal); both nullable, filled by the person or by the suggestion.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0052"
down_revision: str | None = "0051"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("user_asset_profiles", sa.Column("cnpj", sa.String(length=14), nullable=True))
    op.add_column(
        "user_asset_profiles", sa.Column("legal_name", sa.String(length=120), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("user_asset_profiles", "legal_name")
    op.drop_column("user_asset_profiles", "cnpj")
