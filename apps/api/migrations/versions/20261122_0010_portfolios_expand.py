"""portfolios: table, nullable portfolio_id and backfill into the main portfolio

Revision ID: 0010
Revises: 0009
Create Date: 2026-11-22 13:00:00

Expand step (the contract step is 0011):
- `portfolios`: one person, many portfolios; a partial unique index keeps one main
  portfolio per person (the one whose income tax is computed).
- every person gets "Carteira principal", and every row of the per-portfolio tables
  (imports, trades, income, corporate events, holdings and their entries, class
  targets, asset settings) points to it.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

SCOPED_TABLES = (
    "imports",
    "trades",
    "income_events",
    "corporate_events",
    "holdings",
    "holding_entries",
    "allocation_targets",
    "user_asset_settings",
)


def upgrade() -> None:
    op.create_table(
        "portfolios",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("is_main", sa.Boolean(), server_default="false", nullable=False),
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
            "char_length(name) BETWEEN 1 AND 60", name=op.f("ck_portfolios__name_length")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_portfolios__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_portfolios")),
        sa.UniqueConstraint("user_id", "id", name=op.f("uq_portfolios__user_id_id")),
    )
    op.create_index(
        "uq_portfolios__user_id_main",
        "portfolios",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("is_main"),
    )
    op.execute(
        "INSERT INTO portfolios (id, user_id, name, is_main) "
        "SELECT gen_random_uuid(), id, 'Carteira principal', true FROM users"
    )
    for table in SCOPED_TABLES:
        op.add_column(table, sa.Column("portfolio_id", sa.Uuid(), nullable=True))
        op.execute(
            f"UPDATE {table} AS t SET portfolio_id = p.id "  # noqa: S608 - nome fixo da tupla acima
            "FROM portfolios AS p WHERE p.user_id = t.user_id AND p.is_main"
        )


def downgrade() -> None:
    bind = op.get_bind()
    merged = bind.scalar(
        sa.text(
            "SELECT count(*) FROM (SELECT user_id FROM portfolios GROUP BY user_id "
            "HAVING count(*) > 1) AS many"
        )
    )
    if merged:
        msg = (
            f"{merged} pessoa(s) com mais de uma carteira: voltar para a 0009 juntaria "
            "carteiras diferentes. Apague as carteiras extras antes."
        )
        raise RuntimeError(msg)
    for table in SCOPED_TABLES:
        op.drop_column(table, "portfolio_id")
    op.drop_index("uq_portfolios__user_id_main", table_name="portfolios")
    op.drop_table("portfolios")
