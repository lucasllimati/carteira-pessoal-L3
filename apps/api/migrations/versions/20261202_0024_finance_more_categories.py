"""finance: more default categories for people already using Finanças

Revision ID: 0024
Revises: 0023
Create Date: 2026-12-02 18:00:00

New defaults (domain/finance/categories.py): the expense "Para terceiros (a receber)"
(paying for someone and being paid back nets out in the same category) and more income
kinds (pró-labore, company profits, freelance, bonus, rents, sale of goods, gifts, debts
received, tax refund, cashback). New people get them from the defaults; this adds them
once for everyone who already has categories. A category the person already has under
the same name or a known equivalent (ignoring case and accents, same kind) counts as
already there: "Retirada de Lucro" covers "Lucros e dividendos da empresa". Deleting one
afterwards is final: this never runs again.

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


# Nomes que já fazem o papel de uma categoria nova (sem caixa e sem acento).
ALIASES: dict[str, tuple[str, ...]] = {
    "Para terceiros (a receber)": (
        "para terceiros",
        "terceiros",
        "a receber",
        "emprestimo",
        "emprestimos",
        "emprestado",
    ),
    "Pró-labore": ("pro labore", "prolabore"),
    "Lucros e dividendos da empresa": (
        "retirada de lucro",
        "retirada de lucros",
        "lucro",
        "lucros",
        "dividendos",
        "distribuicao de lucro",
        "distribuicao de lucros",
    ),
    "Freelas e serviços": ("freela", "freelas", "freelance", "servicos", "prestacao de servicos"),
    "13º, férias e bônus": ("decimo terceiro", "ferias", "bonus", "plr"),
    "Aluguéis recebidos": ("aluguel", "alugueis", "aluguel recebido"),
    "Venda de bens": ("venda", "vendas"),
    "Presentes recebidos": ("presente", "presentes"),
    "Dívidas recebidas": (
        "divida recebida",
        "dividas",
        "recebimento de divida",
        "emprestimo recebido",
    ),
    "Restituição de IR": ("restituicao", "restituicao ir", "restituicao do ir"),
    "Cashback e prêmios": ("cashback", "premio", "premios"),
}

# SQL fixo: os dados entram só como parâmetros (listas). Nomes comparados em minúsculas e
# sem acento, no próprio banco (sem extensão unaccent).
_INSERT = """
INSERT INTO finance_categories (id, user_id, kind, name)
SELECT gen_random_uuid(), people.user_id, new.kind, new.name
FROM (SELECT DISTINCT user_id FROM finance_categories) AS people
CROSS JOIN unnest(CAST(:kinds AS text[]), CAST(:names AS text[])) AS new(kind, name)
WHERE NOT EXISTS (
    SELECT 1 FROM finance_categories AS c
    WHERE c.user_id = people.user_id AND c.kind = new.kind
    AND (
        translate(lower(c.name), 'áàâãäéèêëíìîïóòôõöúùûüç', 'aaaaaeeeeiiiiooooouuuuc')
        = translate(lower(new.name), 'áàâãäéèêëíìîïóòôõöúùûüç', 'aaaaaeeeeiiiiooooouuuuc')
        OR translate(lower(c.name), 'áàâãäéèêëíìîïóòôõöúùûüç', 'aaaaaeeeeiiiiooooouuuuc') IN (
            SELECT known.alias
            FROM unnest(CAST(:alias_for AS text[]), CAST(:aliases AS text[]))
                AS known(name, alias)
            WHERE known.name = new.name
        )
    )
)
ON CONFLICT (user_id, kind, name) DO NOTHING
"""

_DELETE = """
DELETE FROM finance_categories AS c
USING unnest(CAST(:kinds AS text[]), CAST(:names AS text[])) AS new(kind, name)
WHERE c.kind = new.kind AND c.name = new.name
AND NOT EXISTS (SELECT 1 FROM finance_transactions t WHERE t.category_id = c.id)
AND NOT EXISTS (SELECT 1 FROM finance_rules r WHERE r.category_id = c.id)
AND NOT EXISTS (SELECT 1 FROM finance_budgets b WHERE b.category_id = c.id)
AND NOT EXISTS (SELECT 1 FROM finance_forecasts f WHERE f.category_id = c.id)
"""


def _new() -> dict[str, list[str]]:
    return {"kinds": [kind for kind, _ in NEW], "names": [name for _, name in NEW]}


def upgrade() -> None:
    pairs = [(name, alias) for name, aliases in ALIASES.items() for alias in aliases]
    op.get_bind().execute(
        sa.text(_INSERT),
        {
            **_new(),
            "alias_for": [name for name, _ in pairs],
            "aliases": [alias for _, alias in pairs],
        },
    )


def downgrade() -> None:
    op.get_bind().execute(sa.text(_DELETE), _new())
