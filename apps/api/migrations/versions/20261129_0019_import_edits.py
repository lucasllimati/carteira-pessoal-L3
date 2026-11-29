"""edit and delete imported trades and income: edited_at and import_exclusions

Revision ID: 0019
Revises: 0018
Create Date: 2026-11-29 12:00:00

A row that came from a file can be corrected in place: it keeps its import and its
dedupe key (so importing the file again finds it) and gets `edited_at`. A deleted row
leaves its key in `import_exclusions` (per portfolio, `trade` or `income`), so importing
the same line again does not bring it back. Only the key (a hash) is kept, no values.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("trades", sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column(
        "income_events", sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.create_table(
        "import_exclusions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("portfolio_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=6), nullable=False),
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
            "kind IN ('trade', 'income')", name=op.f("ck_import_exclusions__kind_valid")
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_import_exclusions__user_id__users"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "portfolio_id"],
            ["portfolios.user_id", "portfolios.id"],
            name=op.f("fk_import_exclusions__user_id__portfolios"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_import_exclusions")),
        sa.UniqueConstraint(
            "portfolio_id",
            "kind",
            "dedupe_key",
            name=op.f("uq_import_exclusions__portfolio_id_kind_dedupe_key"),
        ),
    )
    op.create_index(op.f("ix_import_exclusions__user_id"), "import_exclusions", ["user_id"])


def downgrade() -> None:
    # As linhas excluídas não voltam (já tinham saído); só se perde a lembrança da chave.
    op.drop_index(op.f("ix_import_exclusions__user_id"), table_name="import_exclusions")
    op.drop_table("import_exclusions")
    op.drop_column("income_events", "edited_at")
    op.drop_column("trades", "edited_at")
