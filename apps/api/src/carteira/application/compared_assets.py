"""Ativos escolhidos pela pessoa para comparar com a Rentabilidade (ADR 0015, 29/12/2026).

Qualquer código com preço no Yahoo: da B3, do exterior ou criptomoeda, tenha a pessoa ou não.

- Conta como a carteira conta: os proventos entram (brutos, reinvestidos na data-ex) e um
  desdobramento não parece queda (`total_return`).
- Na moeda da série: um ativo em dólar vezes o dólar do dia; um da B3 numa série em dólar,
  dividido por ele.
- Só com o opt-in de cotações, e só os códigos saem, com o mesmo período para todos.
- `load_side_by_side` (tela Comparar): cada um com e sem proventos, a oscilação e o quanto
  pagou em 12 meses, sem depender da carteira da pessoa.
- Sem resposta de alguma das partes (preços, desdobramentos, proventos) ou com preço parado,
  o ativo sai vazio: metade da conta seria um número errado.
"""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext

from carteira.application.price_history import PriceStore, closes_for
from carteira.application.price_ranges import fresh_tickers
from carteira.application.public_history import SINCE, PublicHistoryProvider, load_history
from carteira.domain.errors import DomainError
from carteira.domain.ledger import normalize_ticker
from carteira.domain.market import PriceHistoryProvider
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency
from carteira.domain.portfolio.classes import crypto_base, quote_currency
from carteira.domain.portfolio.price_trend import volatility
from carteira.domain.portfolio.returns import (
    close_index,
    converted_closes,
    period_pct,
    total_return,
)

MAX_COMPARED = 3
# Último fechamento mais velho que isto: o ativo saiu da bolsa ou mudou de código.
STALE_DAYS = 15
# A tela Comparar mostra até 5; a colocação de um ativo entre os do mesmo tipo pede em lotes.
MAX_SIDE_BY_SIDE = 10
_YEAR = timedelta(days=365)
_DOLLAR = "BRL=X"  # reais por dólar


class TooManyComparedError(DomainError):
    """Mais ativos do que cabem no gráfico."""


def compared_codes(raw: Iterable[str], limit: int = MAX_COMPARED) -> list[str]:
    """Os códigos normalizados, sem repetir, na ordem pedida (BTC-USD vira BTC)."""
    codes = [normalize_ticker(code) for code in raw]
    unique = list(dict.fromkeys(crypto_base(code) or code for code in codes))
    if len(unique) > limit:
        raise TooManyComparedError(f"Compare com até {limit} ativos de cada vez.")
    return unique


def load_compared(
    prices: PriceStore,
    history: PriceHistoryProvider,
    public: PublicHistoryProvider,
    codes: Sequence[str],
    *,
    currency: Currency,
    days: Sequence[date],
    today: date,
) -> dict[str, dict[date, Decimal]]:
    """Por código, quanto vale em cada fechamento uma ação comprada no começo, na moeda da
    série; vazio quando não dá para comparar."""
    if not codes or not days:
        return {}
    traded = {code: quote_currency(code) for code in codes}
    wanted: dict[str, tuple[Currency, date | None]] = {
        code: (money, None) for code, money in traded.items()
    }
    if any(money is not currency for money in traded.values()):
        wanted[_DOLLAR] = (Currency.BRL, None)
    closes = closes_for(prices, history, wanted, days, today)
    fresh = {
        code
        for money in Currency
        for code in fresh_tickers(prices, [c for c in codes if traded[c] is money], money, today)
    }
    splits = public.splits(traded)
    dividends = public.dividends({code: (money, SINCE, today) for code, money in traded.items()})
    rates = closes.get(_DOLLAR, {})
    result: dict[str, dict[date, Decimal]] = {}
    for code, money in traded.items():
        own, split, paid = closes.get(code, {}), splits.get(code), dividends.get(code)
        stale = not own or max(own) < today - timedelta(days=STALE_DAYS)
        if stale or code not in fresh or split is None or paid is None:
            result[code] = {}
            continue
        worth = total_return(own, split, paid)
        result[code] = worth if money is currency else _converted(worth, money, rates)
    return result


@dataclass(frozen=True, slots=True)
class SideAsset:
    """Um ativo da tela Comparar. Preço e proventos na moeda dele; as séries, na pedida."""

    code: str
    currency: Currency
    last: tuple[date, Decimal] | None = None
    # Proventos brutos dos últimos 12 meses, por ação de hoje, e quanto são do último preço (%).
    paid: Decimal | None = None
    dividend_yield: Decimal | None = None
    # Base 100 no primeiro dia, com os proventos reinvestidos e só o preço.
    values: tuple[Decimal | None, ...] = ()
    price_values: tuple[Decimal | None, ...] = ()
    total: Decimal | None = None
    price_total: Decimal | None = None
    volatility: Decimal | None = None


def load_side_by_side(
    prices: PriceStore,
    history: PriceHistoryProvider,
    public: PublicHistoryProvider,
    codes: Sequence[str],
    *,
    currency: Currency,
    days: Sequence[date],
    today: date,
) -> list[SideAsset]:
    """Cada código com e sem proventos nos mesmos dias. Sem a resposta inteira do provedor, o
    ativo sai só com o código, como em `load_compared`."""
    traded = {code: quote_currency(code) for code in codes}
    wanted: dict[str, tuple[Currency, date | None]] = {
        code: (money, None) for code, money in traded.items()
    }
    if any(money is not currency for money in traded.values()):
        wanted[_DOLLAR] = (Currency.BRL, None)
    # Um ano a mais de leitura: a oscilação é sempre a dos últimos 12 meses.
    year_ago = today - _YEAR
    closes = closes_for(prices, history, wanted, sorted({*days, year_ago}), today)
    rates = closes.get(_DOLLAR, {})
    result = []
    for code, money in traded.items():
        own = closes.get(code, {})
        found = load_history(public, code, money, today=today) if own else None
        if found is None or max(own) < today - timedelta(days=STALE_DAYS):
            result.append(SideAsset(code, money))
            continue
        last = max(own)
        with_income = total_return(own, found.splits, found.dividends)
        only_price = total_return(own, found.splits, [])

        def index(
            worth: dict[date, Decimal], money: Currency = money
        ) -> tuple[Decimal | None, ...]:
            shown = worth if money is currency else _converted(worth, money, rates)
            return tuple(close_index(days, shown))

        values, price_values = index(with_income), index(only_price)
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            yielded = found.last_12_months / own[last] * 100 if own[last] > 0 else None
        result.append(
            SideAsset(
                code,
                money,
                last=(last, own[last]),
                paid=found.last_12_months,
                dividend_yield=yielded,
                values=values,
                price_values=price_values,
                total=period_pct(values),
                price_total=period_pct(price_values),
                volatility=volatility(
                    sorted((d, v) for d, v in only_price.items() if d > year_ago)
                ),
            )
        )
    return result


def _converted(
    worth: dict[date, Decimal], money: Currency, rates: dict[date, Decimal]
) -> dict[date, Decimal]:
    if money is Currency.USD:
        return converted_closes(worth, rates)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        inverse = {day: 1 / rate for day, rate in rates.items()}
    return converted_closes(worth, inverse)
