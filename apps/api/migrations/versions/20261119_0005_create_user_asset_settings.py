"""create user asset settings (ceiling price and target inside the asset class)

Revision ID: 0005
Revises: 0004
Create Date: 2026-11-19 15:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_ASSET_CLASSES = (
    "('acoes', 'fiis', 'etfs', 'bdrs', 'stocks', 'etfs_exterior', 'reits', "
    "'renda_fixa', 'tesouro', 'fundos', 'cripto', 'caixa', 'outros')"
)


def upgrade() -> None:
    op.create_table(
        "user_asset_settings",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("ticker", sa.String(length=12), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("ceiling_price", sa.Numeric(precision=20, scale=8), nullable=True),
        sa.Column("target_class", sa.String(length=24), nullable=True),
        sa.Column("target_pct", sa.Numeric(precision=5, scale=2), nullable=True),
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
            "currency IN ('BRL', 'USD')", name=op.f("ck_user_asset_settings__currency_valid")
        ),
        sa.CheckConstraint(
            "ceiling_price IS NULL OR ceiling_price > 0",
            name=op.f("ck_user_asset_settings__ceiling_price_positive"),
        ),
        sa.CheckConstraint(
            f"target_class IS NULL OR target_class IN {_ASSET_CLASSES}",
            name=op.f("ck_user_asset_settings__target_class_valid"),
        ),
        sa.CheckConstraint(
            "target_pct IS NULL OR (target_pct >= 0 AND target_pct <= 100)",
            name=op.f("ck_user_asset_settings__target_pct_range"),
        ),
        sa.CheckConstraint(
            "(target_class IS NULL) = (target_pct IS NULL)",
            name=op.f("ck_user_asset_settings__target_complete"),
        ),
        sa.CheckConstraint(
            "ceiling_price IS NOT NULL OR target_pct IS NOT NULL",
            name=op.f("ck_user_asset_settings__not_empty"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_asset_settings__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "ticker", name=op.f("pk_user_asset_settings")),
    )


def downgrade() -> None:
    op.drop_table("user_asset_settings")
