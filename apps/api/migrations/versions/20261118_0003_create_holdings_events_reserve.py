"""create holdings, corporate events and reserve goals; new asset classes

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-18 10:00:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_OLD_CLASSES = "('acoes', 'fiis', 'etfs', 'bdrs', 'stocks', 'etfs_exterior', 'reits', 'outros')"
_NEW_CLASSES = (
    "('acoes', 'fiis', 'etfs', 'bdrs', 'stocks', 'etfs_exterior', 'reits', "
    "'renda_fixa', 'tesouro', 'fundos', 'cripto', 'caixa', 'outros')"
)
_ADDED_CLASSES = "('renda_fixa', 'tesouro', 'fundos', 'cripto', 'caixa')"


def _replace_class_checks(classes: str) -> None:
    for table in ("user_asset_classes", "allocation_targets"):
        name = op.f(f"ck_{table}__asset_class_valid")
        op.drop_constraint(name, table, type_="check")
        op.create_check_constraint(name, table, f"asset_class IN {classes}")


def upgrade() -> None:
    _replace_class_checks(_NEW_CLASSES)
    op.create_table(
        "corporate_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("import_id", sa.Uuid(), nullable=True),
        sa.Column("event_date", sa.Date(), nullable=False),
        sa.Column("ticker", sa.String(length=12), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("quantity", sa.Numeric(precision=28, scale=10), nullable=False),
        sa.Column("unit_cost", sa.Numeric(precision=20, scale=8), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("dedupe_key", sa.String(length=64), nullable=False),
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
        sa.CheckConstraint("quantity > 0", name=op.f("ck_corporate_events__quantity_positive")),
        sa.CheckConstraint(
            "unit_cost IS NULL OR unit_cost >= 0",
            name=op.f("ck_corporate_events__unit_cost_not_negative"),
        ),
        sa.CheckConstraint(
            "unit_cost IS NULL OR kind IN ('bonus', 'subscription')",
            name=op.f("ck_corporate_events__unit_cost_kind"),
        ),
        sa.CheckConstraint(
            "kind IN ('split', 'reverse_split', 'bonus', 'subscription')",
            name=op.f("ck_corporate_events__kind_valid"),
        ),
        sa.CheckConstraint(
            "currency IN ('BRL', 'USD')", name=op.f("ck_corporate_events__currency_valid")
        ),
        sa.ForeignKeyConstraint(
            ["import_id"],
            ["imports.id"],
            name=op.f("fk_corporate_events__import_id__imports"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_corporate_events__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_corporate_events")),
        sa.UniqueConstraint(
            "user_id", "dedupe_key", name=op.f("uq_corporate_events__user_id_dedupe_key")
        ),
    )
    op.create_index(
        op.f("ix_corporate_events__user_id_event_date"),
        "corporate_events",
        ["user_id", "event_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_corporate_events__import_id"), "corporate_events", ["import_id"], unique=False
    )
    op.create_table(
        "holdings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("asset_class", sa.String(length=24), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("institution", sa.String(length=80), nullable=True),
        sa.Column("is_emergency_reserve", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("source_ref", sa.String(length=64), nullable=True),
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
            f"asset_class IN {_NEW_CLASSES}", name=op.f("ck_holdings__asset_class_valid")
        ),
        sa.CheckConstraint("currency IN ('BRL', 'USD')", name=op.f("ck_holdings__currency_valid")),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_holdings__user_id__users"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_holdings")),
        sa.UniqueConstraint("user_id", "source_ref", name=op.f("uq_holdings__user_id_source_ref")),
        sa.UniqueConstraint("user_id", "id", name=op.f("uq_holdings__user_id_id")),
    )
    op.create_index(op.f("ix_holdings__user_id"), "holdings", ["user_id"], unique=False)
    op.create_table(
        "holding_entries",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("holding_id", sa.Uuid(), nullable=False),
        sa.Column("import_id", sa.Uuid(), nullable=True),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(length=16), nullable=False),
        sa.Column("amount", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("dedupe_key", sa.String(length=64), nullable=False),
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
            "kind IN ('deposit', 'withdrawal', 'balance', 'close')",
            name=op.f("ck_holding_entries__kind_valid"),
        ),
        sa.CheckConstraint("amount >= 0", name=op.f("ck_holding_entries__amount_not_negative")),
        sa.CheckConstraint(
            "kind IN ('balance', 'close') OR amount > 0",
            name=op.f("ck_holding_entries__flow_positive"),
        ),
        sa.CheckConstraint(
            "kind <> 'close' OR amount = 0",
            name=op.f("ck_holding_entries__close_without_amount"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "holding_id"],
            ["holdings.user_id", "holdings.id"],
            name=op.f("fk_holding_entries__user_id__holdings"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["import_id"],
            ["imports.id"],
            name=op.f("fk_holding_entries__import_id__imports"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_holding_entries__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_holding_entries")),
        sa.UniqueConstraint(
            "user_id", "dedupe_key", name=op.f("uq_holding_entries__user_id_dedupe_key")
        ),
    )
    op.create_index(
        op.f("ix_holding_entries__holding_id_entry_date"),
        "holding_entries",
        ["holding_id", "entry_date"],
        unique=False,
    )
    op.create_index(
        op.f("ix_holding_entries__user_id"), "holding_entries", ["user_id"], unique=False
    )
    op.create_index(
        op.f("ix_holding_entries__import_id"), "holding_entries", ["import_id"], unique=False
    )
    op.create_table(
        "reserve_goals",
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("monthly_cost", sa.Numeric(precision=20, scale=2), nullable=False),
        sa.Column("months", sa.Integer(), nullable=False),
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
            "monthly_cost > 0", name=op.f("ck_reserve_goals__monthly_cost_positive")
        ),
        sa.CheckConstraint("months BETWEEN 1 AND 120", name=op.f("ck_reserve_goals__months_range")),
        sa.CheckConstraint(
            "currency IN ('BRL', 'USD')", name=op.f("ck_reserve_goals__currency_valid")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_reserve_goals__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("user_id", "currency", name=op.f("pk_reserve_goals")),
    )


def downgrade() -> None:
    op.drop_table("reserve_goals")
    op.drop_index(op.f("ix_holding_entries__import_id"), table_name="holding_entries")
    op.drop_index(op.f("ix_holding_entries__user_id"), table_name="holding_entries")
    op.drop_index(op.f("ix_holding_entries__holding_id_entry_date"), table_name="holding_entries")
    op.drop_table("holding_entries")
    op.drop_index(op.f("ix_holdings__user_id"), table_name="holdings")
    op.drop_table("holdings")
    op.drop_index(op.f("ix_corporate_events__import_id"), table_name="corporate_events")
    op.drop_index(op.f("ix_corporate_events__user_id_event_date"), table_name="corporate_events")
    op.drop_table("corporate_events")
    # As classes novas não existem na versão anterior: escolha volta à sugestão e a
    # meta dessas classes sai (a soma da moeda deixa de dar 100% e pede revisão).
    op.execute(f"DELETE FROM user_asset_classes WHERE asset_class IN {_ADDED_CLASSES}")
    op.execute(f"DELETE FROM allocation_targets WHERE asset_class IN {_ADDED_CLASSES}")
    _replace_class_checks(_OLD_CLASSES)
