"""Sugestões pelo histórico em Finanças (`domain.finance.suggestions`): só leitura.

Olha os lançamentos dos últimos `HISTORY_MONTHS` meses (o bastante para ver um gasto
anual duas vezes), fora das transferências, decifrando as descrições da própria pessoa.
Gastos que voltam só em reais (como as previsões); regras em qualquer moeda. O que uma
previsão ou um recorrente de saída já cobre não volta como sugestão; a conta que o
recorrente usaria é a da cobrança mais recente, e some se ela está arquivada.

Da mesma leitura saem as cobranças para conferir (`domain.finance.charges`): as que ficaram
mais caras, as repetidas e as tarifas e o IOF do ano, só em reais.
"""

from dataclasses import dataclass, replace
from datetime import date

from carteira.application.finance import recurring as recurring_cases
from carteira.application.finance.categorize import rules
from carteira.application.finance.context import DESCRIPTION, Finance
from carteira.application.finance.forecasts import list_forecasts
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.charges import (
    PriceRise,
    RepeatedCharge,
    YearFees,
    price_rises,
    repeated_charges,
    year_fees,
)
from carteira.domain.finance.forecast import Planned, Recurrence
from carteira.domain.finance.rules import suggest_pattern
from carteira.domain.finance.suggestions import (
    Fixed,
    RecurringExpense,
    RuleSuggestion,
    Seen,
    recurring_expenses,
    rule_suggestions,
)
from carteira.domain.finance.text import normalize
from carteira.domain.money import Currency

HISTORY_MONTHS = 25


@dataclass(frozen=True, slots=True)
class Suggestions:
    recurring: list[RecurringExpense]
    rules: list[RuleSuggestion]
    price_rises: list[PriceRise]
    repeated: list[RepeatedCharge]
    fees: YearFees


def _fixed(fin: Finance) -> list[Fixed]:
    """Os recorrentes de saída em reais e de conta ativa, com o mês em que terminam."""
    return [
        Fixed(
            pattern=suggest_pattern(fin.open(recurring_cases.DESCRIPTION, row.description)),
            category_id=row.category_id,
            amount=-row.amount,
            every=row.every_months,
            end=None if row.end_month is None else YearMonth.from_date(row.end_month),
        )
        for row in recurring_cases.expense_models(fin)
    ]


def suggestions(fin: Finance, today: date) -> Suggestions:
    current = YearMonth.from_date(today)
    accounts = fin.repo.accounts(fin.user_id)
    if not accounts:
        return Suggestions([], [], [], [], year_fees([], today.year))
    brl = {a.id for a in accounts if a.currency == Currency.BRL.value}
    rows = fin.repo.transactions(
        fin.user_id, start=current.shift(1 - HISTORY_MONTHS).first_day(), end=today
    )
    seen = [
        Seen(
            normalize(fin.open(DESCRIPTION, row.description)),
            row.account_id,
            YearMonth.from_date(row.posted_on),
            row.amount,
            row.category_id,
            row.category_source == "manual",
            row.posted_on.day,
        )
        for row in rows
        if row.transfer_id is None
    ]
    neutral = {c.id for c in fin.repo.categories(fin.user_id) if c.is_neutral}
    planned = [
        Planned(f.category_id, f.amount, Recurrence(f.start, f.every, f.end))
        for f in list_forecasts(fin)
    ]
    usable = {a.id for a in accounts if not a.is_archived}
    in_brl = [s for s in seen if s.account_id in brl]
    spending = [s for s in in_brl if s.category_id not in neutral]
    found = recurring_expenses(
        spending,
        current,
        planned,
        _fixed(fin),
    )
    return Suggestions(
        recurring=[
            item if item.account_id in usable else replace(item, account_id=None) for item in found
        ],
        rules=rule_suggestions(seen, rules(fin)),
        price_rises=price_rises(spending, current),
        repeated=repeated_charges(spending, current),
        fees=year_fees(in_brl, today.year),
    )
