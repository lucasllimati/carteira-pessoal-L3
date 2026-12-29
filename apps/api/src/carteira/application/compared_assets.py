"""Ativos escolhidos pela pessoa para comparar com a Rentabilidade (ADR 0015, 29/12/2026).

Qualquer código com preço no Yahoo: da B3, do exterior ou criptomoeda, tenha a pessoa ou não.

- Conta como a carteira conta: os proventos entram (brutos, reinvestidos na data-ex) e um
  desdobramento não parece queda (`total_return`).
- Na moeda da série: um ativo em dólar vezes o dólar do dia; um da B3 numa série em dólar,
  dividido por ele.
- Só com o opt-in de cotações, e só os códigos saem, com o mesmo período para todos.
- Sem resposta de alguma das partes (preços, desdobramentos, proventos) ou com preço parado,
  o ativo sai vazio: metade da conta seria um número errado.
"""

from collections.abc import Iterable, Sequence
from datetime import date, timedelta
from decimal import Decimal, localcontext

from carteira.application.price_history import PriceStore, closes_for
from carteira.application.price_ranges import fresh_tickers
from carteira.application.public_history import SINCE, PublicHistoryProvider
from carteira.domain.errors import DomainError
from carteira.domain.ledger import normalize_ticker
from carteira.domain.market import PriceHistoryProvider
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency
from carteira.domain.portfolio.classes import crypto_base, quote_currency
from carteira.domain.portfolio.returns import converted_closes, total_return

MAX_COMPARED = 3
# Último fechamento mais velho que isto: o ativo saiu da bolsa ou mudou de código.
STALE_DAYS = 15
_DOLLAR = "BRL=X"  # reais por dólar


class TooManyComparedError(DomainError):
    """Mais ativos do que cabem no gráfico."""


def compared_codes(raw: Iterable[str]) -> list[str]:
    """Os códigos normalizados, sem repetir, na ordem pedida (BTC-USD vira BTC)."""
    codes = [normalize_ticker(code) for code in raw]
    unique = list(dict.fromkeys(crypto_base(code) or code for code in codes))
    if len(unique) > MAX_COMPARED:
        raise TooManyComparedError(f"Compare com até {MAX_COMPARED} ativos de cada vez.")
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


def _converted(
    worth: dict[date, Decimal], money: Currency, rates: dict[date, Decimal]
) -> dict[date, Decimal]:
    if money is Currency.USD:
        return converted_closes(worth, rates)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        inverse = {day: 1 / rate for day, rate in rates.items()}
    return converted_closes(worth, inverse)
