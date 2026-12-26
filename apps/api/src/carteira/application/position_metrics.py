"""Números de cada posição para a tela de posições: resultado com proventos, variação
do dia em dinheiro, preço teto (com a sugestão Bazin) e o balanceamento dentro da classe.

- Proventos do ativo: todos os já pagos até hoje (o histórico inteiro, como fazem as
  corretoras), na moeda da posição. Provento com pagamento futuro ainda não conta. Os
  dos direitos e recibos agrupados (ADR 0029, `groups`) contam no principal; a sugestão
  Bazin, que é por cota, segue só com os do próprio código.
- Variação do dia em dinheiro = valor de mercado x var% ÷ (100 + var%): o quanto a
  posição mudou desde o fechamento anterior. Var% de -99% ou menos fica sem valor
  (cotação suspeita).
- Sugestão Bazin: proventos recorrentes (dividendos, JCP e rendimentos; "outro" fica
  de fora) por ação dos 12 meses até hoje (janela móvel) ÷ 6%. Só aparece com
  proventos na janela. Vai junto o provento por ação (a tela refaz a conta com outra
  taxa) e há quantos meses o ativo está na carteira: com menos de 12, os proventos
  recebidos não cobrem o ano e o teto sai baixo.
- Balanceamento: % do ativo no valor atual das posições da classe (sem os
  investimentos acompanhados pelo valor) e, com meta, quanto falta (+) ou sobra (-)
  para chegar nela. A meta usada é a mesma do plano: se as metas da classe não somam
  100% (um ativo mudou de classe), cada uma vale na proporção da soma. Ativos da
  classe sem meta contam como meta zero.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext

from carteira.application.asset_settings import TickerTargets
from carteira.domain.asset_group import grouped
from carteira.domain.finance.cards import add_months
from carteira.domain.income import RECURRING_INCOME, IncomeEvent, income_by_ticker
from carteira.domain.ledger import LedgerEntry
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.custom_classes import ClassKey
from carteira.domain.portfolio.metrics import (
    bazin_ceiling,
    ceiling_gap_pct,
    dividends_per_share,
    rolling_year_start,
    total_return,
)
from carteira.domain.portfolio.position import quantities_at
from carteira.domain.portfolio.valuation import ValuedPosition

_HUNDRED = Decimal(100)
_YEAR = 12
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
    recurring_per_share: Decimal | None  # base da sugestão: 12 meses até hoje
    months_held: int | None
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
    groups: Mapping[str, str] | None = None  # código → principal (ADR 0029)
    months_held: Mapping[str, int] | None = None  # código → meses seguidos na carteira (até 12)

    def received(self) -> tuple[IncomeEvent, ...]:
        """Proventos já pagos (sem data de hoje, na prévia, todos)."""
        today = self.today
        if today is None:
            return self.income_events
        return tuple(event for event in self.income_events if event.pay_date <= today)


def months_held(
    entries: Iterable[LedgerEntry], tickers: Sequence[str], today: date
) -> dict[str, int]:
    """Meses completos e seguidos com o ativo até hoje, no máximo 12 (vendeu tudo, recomeça)."""
    marks = [add_months(today, -n) for n in range(1, _YEAR + 1)]
    held = quantities_at(entries, ((ticker, day) for ticker in tickers for day in marks))
    return {
        ticker: next((n for n, day in enumerate(marks) if (ticker, day) not in held), _YEAR)
        for ticker in tickers
    }


def position_metrics(
    valued: Iterable[ValuedPosition],
    classes: Mapping[str, ClassKey],
    extra: MetricsInput,
) -> dict[str, PositionMetrics]:
    items = list(valued)
    paid = extra.received()
    income = income_by_ticker(grouped(paid, extra.groups or {}))
    recurring = _recurring_by_ticker(paid)
    class_totals: dict[tuple[Currency, ClassKey], Money] = {}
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
        per_share = _per_share(item, recurring.get((position.ticker, currency), ()), extra.today)
        result[position.ticker] = PositionMetrics(
            income=received,
            total_return=result_value,
            total_return_pct=result_pct,
            day_change=day_change,
            ceiling=ceiling,
            ceiling_gap_pct=gap,
            bazin_ceiling=_bazin(per_share, currency),
            recurring_per_share=per_share,
            months_held=(extra.months_held or {}).get(position.ticker),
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


def _per_share(
    item: ValuedPosition, events: Iterable[IncomeEvent], today: date | None
) -> Decimal | None:
    if today is None:
        return None
    return dividends_per_share(
        events, since=rolling_year_start(today), until=today, quantity_now=item.position.quantity
    )


def _bazin(per_share: Decimal | None, currency: Currency) -> Money | None:
    suggestion = None if per_share is None else bazin_ceiling(per_share)
    return None if suggestion is None else Money(suggestion, currency)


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


def _recurring_by_ticker(
    events: Iterable[IncomeEvent],
) -> dict[tuple[str, Currency], list[IncomeEvent]]:
    result: dict[tuple[str, Currency], list[IncomeEvent]] = {}
    for event in events:
        if event.kind in RECURRING_INCOME:
            result.setdefault((event.ticker, event.amount.currency), []).append(event)
    return result
