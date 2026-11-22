"""portfolios: composite FKs for entry -> holding and row -> import

Revision ID: 0012
Revises: 0011
Create Date: 2026-11-22 19:39:51.731002

Defense in depth after the review of ADR 0009 (the repositories already filter by
portfolio; now the database refuses the mix too):
- a holding entry points to a holding of the **same portfolio**:
  `(portfolio_id, holding_id) -> holdings(portfolio_id, id)`;
- an imported trade, income event, corporate event or holding entry points to an import
  of the **same portfolio**: `(portfolio_id, import_id) -> imports(portfolio_id, id)`, so
  undoing an import never deletes rows of another portfolio. Trades keep `SET NULL`, now
  only on `import_id` (a plain SET NULL would also clear the row's portfolio).

The unique targets are created before the FKs (and dropped after them on downgrade).
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

IMPORTED = (
    ("trades", "SET NULL (import_id)", "SET NULL"),
    ("income_events", "CASCADE", "CASCADE"),
    ("corporate_events", "CASCADE", "CASCADE"),
    ("holding_entries", "CASCADE", "CASCADE"),
)


def upgrade() -> None:
    op.create_unique_constraint(
        op.f("uq_holdings__portfolio_id_id"), "holdings", ["portfolio_id", "id"]
    )
    op.create_unique_constraint(
        op.f("uq_imports__portfolio_id_id"), "imports", ["portfolio_id", "id"]
    )
    op.drop_constraint(
        op.f("fk_holding_entries__user_id__holdings"), "holding_entries", type_="foreignkey"
    )
    op.create_foreign_key(
        op.f("fk_holding_entries__portfolio_id__holdings"),
        "holding_entries",
        "holdings",
        ["portfolio_id", "holding_id"],
        ["portfolio_id", "id"],
        ondelete="CASCADE",
    )
    for table, ondelete, _ in IMPORTED:
        op.drop_constraint(op.f(f"fk_{table}__import_id__imports"), table, type_="foreignkey")
        op.create_foreign_key(
            op.f(f"fk_{table}__portfolio_id__imports"),
            table,
            "imports",
            ["portfolio_id", "import_id"],
            ["portfolio_id", "id"],
            ondelete=ondelete,
        )


def downgrade() -> None:
    for table, _, old_ondelete in IMPORTED:
        op.drop_constraint(op.f(f"fk_{table}__portfolio_id__imports"), table, type_="foreignkey")
        op.create_foreign_key(
            op.f(f"fk_{table}__import_id__imports"),
            table,
            "imports",
            ["import_id"],
            ["id"],
            ondelete=old_ondelete,
        )
    op.drop_constraint(
        op.f("fk_holding_entries__portfolio_id__holdings"), "holding_entries", type_="foreignkey"
    )
    op.create_foreign_key(
        op.f("fk_holding_entries__user_id__holdings"),
        "holding_entries",
        "holdings",
        ["user_id", "holding_id"],
        ["user_id", "id"],
        ondelete="CASCADE",
    )
    op.drop_constraint(op.f("uq_imports__portfolio_id_id"), "imports", type_="unique")
    op.drop_constraint(op.f("uq_holdings__portfolio_id_id"), "holdings", type_="unique")
