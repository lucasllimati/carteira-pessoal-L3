"""finance: more default categories for people already using Finanças

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-02 18:00:00

New defaults (domain/finance/categories.py): the expense "Para terceiros (a receber)"
(paying for someone and being paid back nets out in the same category) and more income
kinds (pró-labore, company profits, freelance, bonus, rents, sale of goods, gifts, debts
received, tax refund, cashback). New people get them from the defaults; this adds them
once for everyone who already has categories (a name that exists stays as is). Deleting
one afterwards is final: this never runs again.

Downgrade removes these categories only where nothing points to them (transactions,
rules, budgets, forecasts), so no data is moved or lost.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0024"
down_revision: str | None = "0023"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW = (
    ("expense", "Para terceiros (a receber)"),
    ("income", "Pró-labore"),
    ("income", "Lucros e dividendos da empresa"),
    ("income", "Freelas e serviços"),
    ("income", "13º, férias e bônus"),
    ("income", "Aluguéis recebidos"),
    ("income", "Venda de bens"),
    ("income", "Presentes recebidos"),
    ("income", "Dívidas recebidas"),
    ("income", "Restituição de IR"),
    ("income", "Cashback e prêmios"),
)


def _params() -> dict[str, str]:
    params: dict[str, str] = {}
    for i, (kind, name) in enumerate(NEW):
        params[f"k{i}"] = kind
        params[f"n{i}"] = name
    return params


def upgrade() -> None:
    values = ", ".join(f"(:k{i}, :n{i})" for i in range(len(NEW)))
    op.get_bind().execute(
        sa.text(
            "INSERT INTO finance_categories (id, user_id, kind, name) "
            "SELECT gen_random_uuid(), people.user_id, new.kind, new.name "
            "FROM (SELECT DISTINCT user_id FROM finance_categories) AS people "
            f"CROSS JOIN (VALUES {values}) AS new(kind, name) "  # noqa: S608 - só placeholders
            # Nomes valem sem caixa (como na tela): quem já tem "pró-labore" não ganha outro.
            "WHERE NOT EXISTS (SELECT 1 FROM finance_categories AS c "
            "WHERE c.user_id = people.user_id AND c.kind = new.kind "
            "AND lower(c.name) = lower(new.name)) "
            "ON CONFLICT (user_id, kind, name) DO NOTHING"
        ),
        _params(),
    )


def downgrade() -> None:
    values = ", ".join(f"(:k{i}, :n{i})" for i in range(len(NEW)))
    op.get_bind().execute(
        sa.text(
            "DELETE FROM finance_categories AS c "
            f"USING (VALUES {values}) AS new(kind, name) "  # noqa: S608 - só placeholders
            "WHERE c.kind = new.kind AND c.name = new.name "
            "AND NOT EXISTS (SELECT 1 FROM finance_transactions t WHERE t.category_id = c.id) "
            "AND NOT EXISTS (SELECT 1 FROM finance_rules r WHERE r.category_id = c.id) "
            "AND NOT EXISTS (SELECT 1 FROM finance_budgets b WHERE b.category_id = c.id) "
            "AND NOT EXISTS (SELECT 1 FROM finance_forecasts f WHERE f.category_id = c.id)"
        ),
        _params(),
    )
