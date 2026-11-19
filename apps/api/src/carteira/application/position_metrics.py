"""Números de cada posição para a tela de posições: resultado com proventos, variação
do dia em dinheiro, preço teto (com a sugestão Bazin) e o balanceamento dentro da classe.

- Proventos do ativo: todos os já pagos até hoje (o histórico inteiro, como fazem as
  corretoras), na moeda da posição. Provento com pagamento futuro ainda não conta.
- Variação do dia em dinheiro = valor de mercado x var% ÷ (100 + var%): o quanto a
  posição mudou desde o fechamento anterior. Var% de -99% ou menos fica sem valor
  (cotação suspeita).
- Sugestão Bazin: proventos recorrentes (dividendos, JCP e rendimentos; "outro" fica
  de fora) por ação dos 12 meses até hoje (janela móvel) ÷ 6%. Só aparece com
  proventos na janela.
- Balanceamento: % do ativo no valor atual das posições da classe (sem os
  investimentos acompanhados pelo valor) e, com meta, quanto falta (+) ou sobra (-)
  para chegar nela. A meta usada é a mesma do plano: se as metas da classe não somam
  100% (um ativo mudou de classe), cada uma vale na proporção da soma. Ativos da
  classe sem meta contam como meta zero.
"""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext

from carteira.application.asset_settings import TickerTargets
from carteira.domain.income import IncomeEvent, IncomeKind, income_by_ticker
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
_SUSPICIOUS_BASE = Decimal(1)  # 100 + var%: abaixo disso a cotação é suspeita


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

    def received(self) -> tuple[IncomeEvent, ...]:
        """Proventos já pagos (sem data de hoje, na prévia, todos)."""
        today = self.today
        if today is None:
            return self.income_events
        return tuple(event for event in self.income_events if event.pay_date <= today)


def position_metrics(
    valued: Iterable[ValuedPosition],
    classes: Mapping[str, AssetClass],
    extra: MetricsInput,
) -> dict[str, PositionMetrics]:
    items = list(valued)
    paid = extra.received()
    income = income_by_ticker(paid)
    recurring = _recurring_by_ticker(paid)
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
            item, class_totals[key], effective_targets((extra.targets or {}).get(key, {}))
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
        if base < _SUSPICIOUS_BASE:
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
    dps = dividends_per_share(
        events, since=_year_before(today), until=today, quantity_now=position.quantity
    )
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


def effective_targets(targets: Mapping[str, Decimal]) -> dict[str, Decimal]:
    """Metas na proporção da soma, como o plano reparte (soma 100% → iguais)."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        total = sum(targets.values(), Decimal(0))
        if total <= 0 or total == _HUNDRED:
            return dict(targets)
        return {ticker: value / total * _HUNDRED for ticker, value in targets.items()}


def _year_before(today: date) -> date:
    """Primeiro dia da janela móvel de 12 meses que termina hoje."""
    try:
        start = today.replace(year=today.year - 1)
    except ValueError:  # 29 de fevereiro
        start = today.replace(year=today.year - 1, day=28)
    return start + timedelta(days=1)


def _recurring_by_ticker(
    events: Iterable[IncomeEvent],
) -> dict[tuple[str, Currency], list[IncomeEvent]]:
    result: dict[tuple[str, Currency], list[IncomeEvent]] = {}
    for event in events:
        if event.kind in _RECURRING:
            result.setdefault((event.ticker, event.amount.currency), []).append(event)
    return result
