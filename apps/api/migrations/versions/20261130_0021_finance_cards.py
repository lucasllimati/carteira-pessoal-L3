"""finance credit cards and table mapping

Revision ID: 0021
Revises: 0020
Create Date: 2026-11-30 09:12:33

Finanças F2 (ADR 0014): a finance account can be a credit card (closing day, due day,
limit and the account that pays the invoice); every account remembers the column mapping
of the spreadsheet (CSV/XLSX) it imports; transactions can come from a spreadsheet
(`origin = 'table'`). Downgrade deletes credit card accounts (and their entries) and the
spreadsheet entries, which the previous schema cannot hold.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0021"
down_revision: str | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Nomes já no padrão da convenção (op.f só dentro da migração em execução).
_ACCOUNT_KIND = "ck_finance_accounts__kind_valid"
_ORIGIN = "ck_finance_transactions__origin_valid"


def upgrade() -> None:
    op.add_column("finance_accounts", sa.Column("closing_day", sa.SmallInteger(), nullable=True))
    op.add_column("finance_accounts", sa.Column("due_day", sa.SmallInteger(), nullable=True))
    op.add_column(
        "finance_accounts",
        sa.Column("credit_limit", sa.Numeric(precision=20, scale=2), nullable=True),
    )
    op.add_column("finance_accounts", sa.Column("payment_account_id", sa.Uuid(), nullable=True))
    op.add_column(
        "finance_accounts",
        sa.Column("table_mapping", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.drop_constraint(op.f(_ACCOUNT_KIND), "finance_accounts", type_="check")
    op.create_check_constraint(
        op.f(_ACCOUNT_KIND), "finance_accounts", "kind IN ('checking', 'savings', 'cash', 'credit_card')"
    )
    op.create_check_constraint(
        op.f("ck_finance_accounts__card_days"),
        "finance_accounts",
        "(kind = 'credit_card') = (closing_day IS NOT NULL AND due_day IS NOT NULL)",
    )
    op.create_check_constraint(
        op.f("ck_finance_accounts__card_days_range"),
        "finance_accounts",
        "(closing_day IS NULL OR closing_day BETWEEN 1 AND 31) "
        "AND (due_day IS NULL OR due_day BETWEEN 1 AND 31)",
    )
    op.create_check_constraint(
        op.f("ck_finance_accounts__credit_limit_positive"),
        "finance_accounts",
        "credit_limit IS NULL OR credit_limit > 0",
    )
    op.drop_constraint(op.f(_ORIGIN), "finance_transactions", type_="check")
    op.create_check_constraint(
        op.f(_ORIGIN), "finance_transactions", "origin IN ('manual', 'ofx', 'table')"
    )


def downgrade() -> None:
    # O que sai: lançamentos de planilha e cartões (com os lançamentos e importações deles).
    # Antes, o outro lado das transferências que tocam essas linhas volta a ser comum.
    op.execute(
        """
        UPDATE finance_transactions SET transfer_id = NULL
        WHERE transfer_id IN (
            SELECT t.transfer_id
            FROM finance_transactions t
            JOIN finance_accounts a ON a.id = t.account_id
            WHERE t.transfer_id IS NOT NULL
              AND (t.origin = 'table' OR a.kind = 'credit_card')
        )
        """
    )
    op.execute("DELETE FROM finance_transactions WHERE origin = 'table'")
    op.execute("DELETE FROM finance_accounts WHERE kind = 'credit_card'")
    op.drop_constraint(op.f(_ORIGIN), "finance_transactions", type_="check")
    op.create_check_constraint(op.f(_ORIGIN), "finance_transactions", "origin IN ('manual', 'ofx')")
    op.drop_constraint(op.f("ck_finance_accounts__credit_limit_positive"), "finance_accounts")
    op.drop_constraint(op.f("ck_finance_accounts__card_days_range"), "finance_accounts")
    op.drop_constraint(op.f("ck_finance_accounts__card_days"), "finance_accounts")
    op.drop_constraint(op.f(_ACCOUNT_KIND), "finance_accounts", type_="check")
    op.create_check_constraint(
        op.f(_ACCOUNT_KIND), "finance_accounts", "kind IN ('checking', 'savings', 'cash')"
    )
    for column in ("table_mapping", "payment_account_id", "credit_limit", "due_day", "closing_day"):
        op.drop_column("finance_accounts", column)
