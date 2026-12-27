"""A categoria que a pessoa sempre usou naquele lugar, aplicada sozinha ao importar.

Só conta o que ela escolheu à mão nos últimos `MONTHS` meses, sempre igual e pelo menos duas
vezes (`domain.finance.guess.History.always`). Categoria fora dos totais ("dinheiro meu") e
"Reembolsos" nunca entram sozinhas: mudam a soma do mês. O lançamento fica marcado
(`category_source = "auto"`), uma regra passa na frente e a pessoa desfaz com um toque.
"""

import uuid
from collections.abc import Callable
from datetime import date
from decimal import Decimal

from carteira.application.finance.context import DESCRIPTION, Finance
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.categories import REIMBURSED_CATEGORY
from carteira.domain.finance.guess import History
from carteira.domain.finance.rules import strip_numbers
from carteira.domain.finance.text import normalize

MONTHS = 24

type Choice = tuple[uuid.UUID, uuid.UUID | None]


def usual_categories(fin: Finance, day: date) -> Callable[[str, Decimal], Choice | None]:
    """Quem responde (texto normalizado, valor) → (categoria, subcategoria) de sempre."""
    skip = {
        c.id
        for c in fin.repo.categories(fin.user_id)
        if c.is_neutral or c.name == REIMBURSED_CATEGORY
    }
    start = YearMonth.from_date(day).shift(-MONTHS).first_day()
    rows = [
        row
        for row in fin.repo.transactions(fin.user_id, start=start)
        if row.category_source == "manual" and row.category_id is not None
    ]
    seen = [
        (strip_numbers(normalize(fin.open(DESCRIPTION, row.description))), row.amount, row)
        for row in rows
    ]
    # A que está em `skip` conta como escolha diferente: o costume deixa de ser "sempre".
    categories = History((text, amount, row.category_id) for text, amount, row in seen)
    subs = History((text, amount, row.subcategory_id) for text, amount, row in seen)

    def pick(text: str, amount: Decimal) -> Choice | None:
        key = strip_numbers(text)
        found = categories.always(key, amount)
        if found is None or found in skip:
            return None
        return found, subs.always(key, amount)

    return pick
