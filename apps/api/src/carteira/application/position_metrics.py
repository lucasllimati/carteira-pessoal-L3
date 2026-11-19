"""Números de cada posição para a tela de posições: resultado com proventos, variação
do dia em dinheiro, preço teto (com a sugestão Bazin) e o balanceamento dentro da classe.

- Proventos do ativo: todos os recebidos (o histórico inteiro, como fazem as
  corretoras), na moeda da posição.
- Variação do dia em dinheiro = valor de mercado x var% ÷ (100 + var%): o quanto a
  posição mudou desde o fechamento anterior.
- Sugestão Bazin: proventos recorrentes (dividendos, JCP e rendimentos; "outro" fica
  de fora) por ação dos últimos 12 meses ÷ 6%. Só aparece com proventos na janela.
- Balanceamento: % do ativo no valor atual das posições da classe (sem os
  investimentos acompanhados pelo valor) e, com meta, quanto falta (+) ou sobra (-)
  para chegar nela. Ativos da classe sem meta contam como meta zero no plano.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from carteira.application.asset_settings import TickerTargets
from carteira.domain.income import IncomeEvent, IncomeKind, income_by_ticker, window_start
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.metrics import (
    bazin_ceiling,
    ceiling_gap_pct,
    dividends_per_share,
    total_return,
)
from carteira.domain.portfolio.valuation import ValuedPosition

_HUNDRED = Decimal(100)
_RECURRING = frozenset({IncomeKind.DIVIDEND, IncomeKind.JCP, IncomeKind.FII_INCOME})


@dataclass(frozen=True, slots=True)
class PositionMetrics:
    income: Money
    total_return: Money | None
    total_return_pct: Decimal | None
    day_change: Money | None
    ceiling: Money | None
    ceiling_gap_pct: Decimal | None
    bazin_ceiling: Money | None
    class_weight_pct: Decimal
    target_pct: Decimal | None
    target_gap: Money | None


@dataclass(frozen=True, slots=True)
class MetricsInput:
    """O que vem do banco para os números novos (tudo vazio na prévia sem login)."""

    income_events: tuple[IncomeEvent, ...] = ()
    ceilings: Mapping[str, Money] | None = None
    targets: TickerTargets | None = None
    today: date | None = None


def position_metrics(
    valued: Iterable[ValuedPosition],
    classes: Mapping[str, AssetClass],
    extra: MetricsInput,
) -> dict[str, PositionMetrics]:
    items = list(valued)
    income = income_by_ticker(extra.income_events)
    recurring = _recurring_by_ticker(extra.income_events)
    class_totals: dict[tuple[Currency, AssetClass], Money] = {}
    for item in items:
        key = (item.position.total_cost.currency, classes[item.position.ticker])
        class_totals[key] = class_totals.get(key, Money.zero(key[0])) + item.current_value
    result: dict[str, PositionMetrics] = {}
    for item in items:
        position = item.position
        currency = position.total_cost.currency
        key = (currency, classes[position.ticker])
        received = income.get((position.ticker, currency), Money.zero(currency))
        result_value, result_pct, day_change = _returns(item, received)
        ceiling, gap = _ceiling(item, (extra.ceilings or {}).get(position.ticker))
        weight, target, target_gap = _balance(
            item, class_totals[key], (extra.targets or {}).get(key, {})
        )
        result[position.ticker] = PositionMetrics(
            income=received,
            total_return=result_value,
            total_return_pct=result_pct,
            day_change=day_change,
            ceiling=ceiling,
            ceiling_gap_pct=gap,
            bazin_ceiling=_bazin(item, recurring.get((position.ticker, currency), ()), extra.today),
            class_weight_pct=weight,
            target_pct=target,
            target_gap=target_gap,
        )
    return result


def _returns(
    item: ValuedPosition, received: Money
) -> tuple[Money | None, Decimal | None, Money | None]:
    if item.market_value is None:
        return None, None, None
    result, pct = total_return(item.market_value, item.position.total_cost, received)
    return result, pct, _day_change(item)


def _day_change(item: ValuedPosition) -> Money | None:
    quote, market = item.quote, item.market_value
    if quote is None or market is None or quote.day_change_pct is None:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        base = _HUNDRED + quote.day_change_pct
        if base <= 0:
            return None
        return Money(market.amount * quote.day_change_pct / base, market.currency)


def _ceiling(item: ValuedPosition, ceiling: Money | None) -> tuple[Money | None, Decimal | None]:
    currency = item.position.total_cost.currency
    if ceiling is None or ceiling.currency != currency:
        return None, None
    quote = item.quote
    gap = (
        None
        if item.market_value is None or quote is None
        else ceiling_gap_pct(ceiling, quote.price)
    )
    return ceiling, gap


def _bazin(item: ValuedPosition, events: Iterable[IncomeEvent], today: date | None) -> Money | None:
    if today is None:
        return None
    position = item.position
    dps = dividends_per_share(events, since=window_start(today), quantity_now=position.quantity)
    if dps is None:
        return None
    suggestion = bazin_ceiling(dps)
    return None if suggestion is None else Money(suggestion, position.total_cost.currency)


def _balance(
    item: ValuedPosition, class_total: Money, targets: Mapping[str, Decimal]
) -> tuple[Decimal, Decimal | None, Money | None]:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        total = class_total.amount
        weight = item.current_value.amount / total * _HUNDRED if total > 0 else Decimal(0)
        target = targets.get(item.position.ticker)
        gap = (
            None
            if target is None
            else Money(total * target / _HUNDRED, class_total.currency) - item.current_value
        )
    return weight, target, gap


def _recurring_by_ticker(
    events: Iterable[IncomeEvent],
) -> dict[tuple[str, Currency], list[IncomeEvent]]:
    result: dict[tuple[str, Currency], list[IncomeEvent]] = {}
    for event in events:
        if event.kind in _RECURRING:
            result.setdefault((event.ticker, event.amount.currency), []).append(event)
    return result
