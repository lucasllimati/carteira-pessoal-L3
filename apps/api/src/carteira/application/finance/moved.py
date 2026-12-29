"""Guardado e investido: o que a pessoa tirou do dia a dia e o que voltou, mês a mês, em reais.

São os lançamentos das categorias fora dos totais (caixinha, investimentos, o que ela marcar) e
as transferências ligadas à conta da corretora (`brokers.py`).
Eles não são gasto nem renda, mas somem do resto de Finanças: aqui aparecem. O que saiu é
guardado, o que entrou é retirado. O rendimento vem junto no resgate; o extrato não separa.
Nada é decifrado.
"""

import uuid
from dataclasses import dataclass
from decimal import Decimal

from carteira.application.finance.brokers import broker_moves
from carteira.application.finance.context import Finance
from carteira.domain.calendar import YearMonth, month_range
from carteira.domain.finance.categories import NOT_SAVED
from carteira.domain.money import Currency

MONTHS = 12


@dataclass(frozen=True, slots=True)
class MovedMonth:
    month: YearMonth
    stored: Decimal
    taken: Decimal


@dataclass(frozen=True, slots=True)
class MovedCategory:
    """No mês escolhido."""

    category_id: uuid.UUID | None  # nulo: foi para a corretora `account_id`
    stored: Decimal
    taken: Decimal
    count: int
    account_id: uuid.UUID | None = None


@dataclass(frozen=True, slots=True)
class MovedMoney:
    months: list[MovedMonth]  # os 12 até o escolhido, do mais antigo
    categories: list[MovedCategory]
    total_stored: Decimal  # desde o primeiro lançamento até o fim do mês escolhido
    total_taken: Decimal


def moved_money(fin: Finance, month: YearMonth) -> MovedMoney:
    neutral = {
        c.id for c in fin.repo.categories(fin.user_id) if c.is_neutral and c.name not in NOT_SAVED
    }
    accounts = {a.id for a in fin.repo.accounts(fin.user_id) if a.currency == Currency.BRL.value}
    zero = Decimal(0)
    by_month: dict[YearMonth, tuple[Decimal, Decimal]] = {}
    here: list[MovedCategory] = []
    if neutral and accounts:
        for year, number, category, stored, taken, count in fin.repo.moved_by_month(
            fin.user_id, neutral, accounts, month.last_day()
        ):
            when = YearMonth(year, number)
            before = by_month.get(when, (zero, zero))
            by_month[when] = (before[0] + stored, before[1] + taken)
            if when == month:
                here.append(MovedCategory(category, stored, taken, count))
    sent: dict[uuid.UUID, tuple[Decimal, Decimal, int]] = {}
    for broker, row in broker_moves(fin, month):
        when = YearMonth.from_date(row.posted_on)
        out, back = (-row.amount, zero) if row.amount < 0 else (zero, row.amount)
        before = by_month.get(when, (zero, zero))
        by_month[when] = (before[0] + out, before[1] + back)
        if when == month:
            seen = sent.get(broker, (zero, zero, 0))
            sent[broker] = (seen[0] + out, seen[1] + back, seen[2] + 1)
    here += [
        MovedCategory(None, out, back, count, broker) for broker, (out, back, count) in sent.items()
    ]
    here.sort(key=lambda c: (-(c.stored + c.taken), str(c.category_id or c.account_id)))
    return MovedMoney(
        months=[
            MovedMonth(m, *by_month.get(m, (zero, zero)))
            for m in month_range(month.shift(1 - MONTHS), month)
        ],
        categories=here,
        total_stored=sum((stored for stored, _ in by_month.values()), zero),
        total_taken=sum((taken for _, taken in by_month.values()), zero),
    )
