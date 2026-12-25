"""Gastos fora do padrão num mês (ideia C5), em reais.

Cada saída com categoria do mês contra as saídas da mesma categoria nos `HISTORY_MONTHS`
meses anteriores (`domain.finance.unusual`). Ficam fora: transferência, categoria neutra,
"Para terceiros" e o que a pessoa já marcou como conferido (é o "está certo" da tela). Só a
descrição do que foi avisado é decifrada.
"""

import uuid
from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal

from carteira.application.finance.context import Finance
from carteira.application.finance.transactions import TransactionView, currencies, view
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.categories import OWED_CATEGORY, CategoryKind
from carteira.domain.finance.unusual import usual_when_unusual
from carteira.domain.money import Currency

HISTORY_MONTHS = 12
MAX_SHOWN = 5


@dataclass(frozen=True, slots=True)
class UnusualSpending:
    transaction: TransactionView
    usual: Decimal


def unusual_spending(fin: Finance, month: YearMonth) -> list[UnusualSpending]:
    """Do maior ao menor, até `MAX_SHOWN`."""
    money = currencies(fin)
    watched = {
        row.id
        for row in fin.repo.categories(fin.user_id)
        if row.kind == CategoryKind.EXPENSE.value
        and not row.is_neutral
        and row.name != OWED_CATEGORY
    }
    history: dict[uuid.UUID, list[Decimal]] = defaultdict(list)
    current = []
    start = month.shift(-HISTORY_MONTHS).first_day()
    for entry in fin.repo.categorized_spending(fin.user_id, start=start, end=month.last_day()):
        if entry.category_id not in watched or money.get(entry.account_id) is not Currency.BRL:
            continue
        if entry.posted_on < month.first_day():
            history[entry.category_id].append(-entry.amount)
        elif not entry.reconciled:
            current.append(entry)
    found = []
    for entry in sorted(current, key=lambda e: (e.amount, str(e.id))):
        usual = usual_when_unusual(-entry.amount, history[entry.category_id])
        if usual is None:
            continue
        row = fin.repo.transaction(fin.user_id, entry.id)
        if row is not None:
            found.append(UnusualSpending(view(fin, row, Currency.BRL), usual))
        if len(found) == MAX_SHOWN:
            break
    return found
