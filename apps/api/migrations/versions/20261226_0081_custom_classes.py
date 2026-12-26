"""custom classes: a class the person names, with a base class that rules the tax

Revision ID: 0081
Revises: 0080
Create Date: 2026-12-26 10:00:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0081"
down_revision: str | None = "0080"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_CLASSES = (
    "('acoes', 'fiis', 'etfs', 'bdrs', 'stocks', 'etfs_exterior', 'reits', "
    "'renda_fixa', 'tesouro', 'fundos', 'cripto', 'caixa', 'outros')"
)
# Tabela e a coluna que aponta para a classe criada pela pessoa.
_LINKS = (
    ("user_asset_classes", "custom_class_id"),
    ("user_asset_settings", "target_custom_class_id"),
    ("holdings", "custom_class_id"),
)


def _timestamps() -> list[sa.Column[object]]:
    return [
        sa.Column(
            name, sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        )
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    op.create_table(
        "user_custom_classes",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(40), nullable=False),
        sa.Column("currency", sa.String(3), nullable=False),
        sa.Column("base_class", sa.String(24), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            f"base_class IN {_CLASSES}", name=op.f("ck_user_custom_classes__base_class_valid")
        ),
        sa.CheckConstraint(
            "currency IN ('BRL', 'USD')", name=op.f("ck_user_custom_classes__currency_valid")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_user_custom_classes__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_custom_classes")),
        sa.UniqueConstraint("user_id", "id", name=op.f("uq_user_custom_classes__user_id_id")),
        sa.UniqueConstraint(
            "user_id",
            "currency",
            "name",
            name=op.f("uq_user_custom_classes__user_id_currency_name"),
        ),
    )
    op.create_table(
        "custom_class_targets",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("portfolio_id", sa.Uuid(), nullable=False),
        sa.Column("custom_class_id", sa.Uuid(), nullable=False),
        sa.Column("target_pct", sa.Numeric(5, 2), nullable=False),
        *_timestamps(),
        sa.CheckConstraint(
            "target_pct >= 0 AND target_pct <= 100",
            name=op.f("ck_custom_class_targets__target_pct_range"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_custom_class_targets__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "portfolio_id"],
            ["portfolios.user_id", "portfolios.id"],
            name=op.f("fk_custom_class_targets__user_id__portfolios"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "custom_class_id"],
            ["user_custom_classes.user_id", "user_custom_classes.id"],
            name=op.f("fk_custom_class_targets__user_id__user_custom_classes"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "portfolio_id", "custom_class_id", name=op.f("pk_custom_class_targets")
        ),
    )
    op.create_index(
        op.f("ix_custom_class_targets__user_id_portfolio_id"),
        "custom_class_targets",
        ["user_id", "portfolio_id"],
    )
    for table, column in _LINKS:
        op.add_column(table, sa.Column(column, sa.Uuid(), nullable=True))
        op.create_foreign_key(
            op.f(f"fk_{table}__user_id__user_custom_classes"),
            table,
            "user_custom_classes",
            ["user_id", column],
            ["user_id", "id"],
            ondelete=f"SET NULL ({column})",
        )
    op.create_check_constraint(
        op.f("ck_user_asset_settings__target_custom_has_base"),
        "user_asset_settings",
        "target_custom_class_id IS NULL OR target_class IS NOT NULL",
    )


def downgrade() -> None:
    # Ativos, investimentos e metas por ativo voltam para a classe-base; a meta da classe
    # criada é somada à da base, para cada carteira continuar em 100%.
    op.execute(
        "INSERT INTO allocation_targets (user_id, portfolio_id, currency, asset_class, target_pct) "
        "SELECT t.user_id, t.portfolio_id, c.currency, c.base_class, SUM(t.target_pct) "
        "FROM custom_class_targets t JOIN user_custom_classes c ON c.id = t.custom_class_id "
        "GROUP BY t.user_id, t.portfolio_id, c.currency, c.base_class "
        "ON CONFLICT (portfolio_id, currency, asset_class) DO UPDATE "
        "SET target_pct = allocation_targets.target_pct + EXCLUDED.target_pct"
    )
    op.execute(
        "DELETE FROM user_asset_settings "
        "WHERE target_custom_class_id IS NOT NULL AND ceiling_price IS NULL"
    )
    op.execute(
        "UPDATE user_asset_settings SET target_class = NULL, target_pct = NULL, "
        "target_custom_class_id = NULL WHERE target_custom_class_id IS NOT NULL"
    )
    op.drop_constraint(
        op.f("ck_user_asset_settings__target_custom_has_base"), "user_asset_settings", type_="check"
    )
    for table, column in reversed(_LINKS):
        op.drop_constraint(
            op.f(f"fk_{table}__user_id__user_custom_classes"), table, type_="foreignkey"
        )
        op.drop_column(table, column)
    op.drop_index(
        op.f("ix_custom_class_targets__user_id_portfolio_id"), table_name="custom_class_targets"
    )
    op.drop_table("custom_class_targets")
    op.drop_table("user_custom_classes")
