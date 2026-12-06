"""Patrimônio ao fim de cada mês, em uma moeda.

- Investimentos de bolsa: pelo custo (valor aplicado), sem oscilação de mercado.
- Investimentos por valor: o valor ao fim do mês, pelos movimentos até ali.
- Contas: saldo inicial mais tudo até o fim do mês; antes da data do saldo inicial a
  conta não existe.
- Cartão: entra com o saldo (negativo é dívida) e toda compra conta, inclusive as de antes
  da data do saldo inicial; o saldo inicial é só a dívida que nenhum arquivo traz.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from carteira.domain.calendar import YearMonth
from carteira.domain.holdings import HoldingEntry, summarize_holding
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency

_ZERO = Decimal("0.00")


@dataclass(frozen=True, slots=True)
class AccountHistory:
    card: bool
    opening_date: date
    opening: Decimal
    flows: Mapping[YearMonth, Decimal]


@dataclass(frozen=True, slots=True)
class NetWorthPoint:
    month: YearMonth
    invested: Decimal
    holdings: Decimal
    accounts: Decimal
    cards: Decimal

    @property
    def total(self) -> Decimal:
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            return self.invested + self.holdings + self.accounts + self.cards


def _balance(account: AccountHistory, month: YearMonth) -> Decimal:
    flows = sum((value for when, value in account.flows.items() if when <= month), _ZERO)
    started = month >= YearMonth.from_date(account.opening_date)
    if account.card:
        # Cartão: toda compra importada é dívida, mesmo a anterior ao saldo inicial; o saldo
        # inicial é só a dívida que não está em arquivo nenhum e vale desde o mês dele.
        return (account.opening if started else _ZERO) + flows
    return account.opening + flows if started else _ZERO


def net_worth_by_month(
    months: Sequence[YearMonth],
    *,
    today: date,
    invested: Mapping[YearMonth, Decimal],
    holdings: Iterable[Sequence[HoldingEntry]],
    accounts: Sequence[AccountHistory],
    currency: Currency = Currency.BRL,
) -> list[NetWorthPoint]:
    """`invested` traz só os meses com valor conhecido; os demais repetem o anterior."""
    series = [list(entries) for entries in holdings]
    points: list[NetWorthPoint] = []
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for month in months:
            end = min(month.last_day(), today)
            known = [when for when in invested if when <= month]
            held = sum(
                (
                    summarize_holding(
                        [e for e in entries if e.entry_date <= end], currency
                    ).current_value.amount
                    for entries in series
                ),
                _ZERO,
            )
            points.append(
                NetWorthPoint(
                    month=month,
                    invested=invested[max(known)] if known else _ZERO,
                    holdings=held,
                    accounts=sum((_balance(a, month) for a in accounts if not a.card), _ZERO),
                    cards=sum((_balance(a, month) for a in accounts if a.card), _ZERO),
                )
            )
    return points
