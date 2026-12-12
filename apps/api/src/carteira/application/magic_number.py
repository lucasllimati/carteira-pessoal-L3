"""Número mágico e metas por ativo: monta o relatório e troca as metas.

- Entram as posições abertas e os ativos com meta.
- Preço de hoje: a cotação (só quando a pessoa pediu cotações) ou, sem ela, o preço
  médio dela. Posição que só tem bonificação sem custo fica sem preço.
- Rendimento por unidade e número mágico: `domain/portfolio/magic.py`. O mês a mês usa o
  preço de hoje (só o rendimento muda) e a quantidade do fim de cada mês.
- Meta por valor compara com o valor de mercado ou, sem cotação, com o valor aplicado.
- As metas só mudam para ativos que a pessoa já negociou na carteira; vários de uma vez,
  tudo ou nada. Auditado sem valores.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, localcontext
from enum import StrEnum

from carteira.adapters.persistence.repositories import (
    AssetGoalRepository,
    AssetRepository,
    AuditRepository,
    IncomeRepository,
    LedgerRepository,
)
from carteira.application.allocation import AssetNotFoundError, resolve_classes
from carteira.domain.errors import DomainError, InvalidTransactionError
from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import normalize_ticker
from carteira.domain.market import Quote, QuoteProvider
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.asset_goals import (
    GoalKind,
    GoalProgress,
    goal_progress,
    validate_steps,
)
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.magic import (
    IncomeBase,
    MonthIncome,
    income_bases,
    magic_level,
    magic_number,
    month_end,
    monthly_income,
    next_level,
    next_round_level,
)
from carteira.domain.portfolio.position import Position, build_portfolio, positions_at

MAX_TICKERS = 200
MAX_REPORT_ASSETS = 300  # como a série de valor: a resposta leva 12 meses por ativo
_HUNDRED = Decimal(100)
_AUDIT_DETAIL_MAX = 200


class MixedCurrencyGoalError(DomainError):
    """Meta por valor para ativos em moedas diferentes."""


class TooManyAssetsError(DomainError):
    """Relatório com mais ativos do que o limite."""


class PriceSource(StrEnum):
    QUOTE = "quote"
    AVERAGE_COST = "average_cost"


@dataclass(frozen=True, slots=True)
class LevelStep:
    """Um degrau: ter `level` vezes o número mágico (`quantity` unidades)."""

    level: int
    quantity: Decimal
    missing_quantity: Decimal
    missing_cost: Money
    progress_pct: Decimal


@dataclass(frozen=True, slots=True)
class BasisView:
    """Uma base de rendimento aplicada à posição de hoje."""

    income_per_unit: Decimal
    magic_number: int | None
    missing_quantity: Decimal | None
    missing_cost: Money | None
    income: Money  # o que a quantidade de hoje rende por período
    progress_pct: Decimal | None
    # Quantas unidades por período o rendimento já compra, o próximo degrau (1 a 10, depois
    # 15, 20, 25, 50, 100…) e o próximo marco redondo, quando ele é outro degrau.
    level: int | None = None
    next_level: LevelStep | None = None
    round_level: LevelStep | None = None


@dataclass(frozen=True, slots=True)
class MonthView:
    month: date
    income_per_unit: Decimal
    average_per_unit: Decimal | None
    magic_number: int | None
    quantity: Decimal


@dataclass(frozen=True, slots=True)
class AssetMagic:
    ticker: str
    currency: Currency
    asset_class: AssetClass
    quantity: Decimal
    price: Money | None
    price_source: PriceSource | None
    months_paid: int
    last_paid_on: date | None
    year_average: BasisView | None
    twelve_months: BasisView | None
    last_payment: BasisView | None
    months: tuple[MonthView, ...]
    goal: GoalProgress | None


@dataclass(frozen=True, slots=True)
class Goal:
    currency: Currency
    kind: GoalKind
    steps: tuple[Decimal, ...]


@dataclass(frozen=True, slots=True)
class Repositories:
    ledger: LedgerRepository
    assets: AssetRepository
    income: IncomeRepository
    goals: AssetGoalRepository


@dataclass(frozen=True, slots=True)
class _Asset:
    """O que se sabe de um ativo antes das contas."""

    ticker: str
    currency: Currency
    position: Position | None
    quote: Quote | None
    events: Sequence[IncomeEvent]
    month_quantities: Sequence[Decimal]

    @property
    def quantity(self) -> Decimal:
        return Decimal(0) if self.position is None else self.position.quantity

    @property
    def price(self) -> tuple[Money | None, PriceSource | None]:
        if self.quote is not None:
            return self.quote.price, PriceSource.QUOTE
        if self.position is None or self.position.average_cost.amount <= 0:
            return None, None
        return self.position.average_cost, PriceSource.AVERAGE_COST

    @property
    def value(self) -> Money | None:
        """Valor de mercado; sem cotação, o aplicado (sem passar pelo preço médio)."""
        if self.position is None:
            return None
        if self.quote is not None:
            return self.quote.price * self.position.quantity
        return self.position.total_cost if self.position.total_cost.amount > 0 else None


def load_report(
    repos: Repositories,
    user_id: uuid.UUID,
    *,
    today: date,
    provider: QuoteProvider | None,
) -> list[AssetMagic]:
    """Um item por ativo em carteira ou com meta, em ordem de código. Com `provider`,
    busca cotações (só os códigos saem)."""
    entries = repos.ledger.list_ledger(user_id)
    positions = build_portfolio(entries).positions
    goals = load_goals(repos.goals, user_id)
    currencies = {code: goal.currency for code, goal in goals.items()}
    currencies |= {code: p.total_cost.currency for code, p in positions.items()}
    if not currencies:
        return []
    if len(currencies) > MAX_REPORT_ASSETS:
        raise TooManyAssetsError(f"Esta tela aceita até {MAX_REPORT_ASSETS} ativos por carteira.")
    quotes = {} if provider is None else provider.get_quotes(currencies)
    months = [date(today.year, number, 1) for number in range(1, today.month + 1)]
    pictures = positions_at(entries, [month_end(first, today) for first in months])
    events = _events_by_asset(repos.income.list_events(user_id))
    classes = resolve_classes(currencies.items(), repos.assets.classes(user_id))
    result: list[AssetMagic] = []
    for code, currency in sorted(currencies.items()):
        quote = quotes.get(code)
        asset = _Asset(
            ticker=code,
            currency=currency,
            position=positions.get(code),
            quote=quote if quote is not None and quote.price.currency == currency else None,
            events=events.get((code, currency), ()),
            month_quantities=[_quantity_in(picture, code) for picture in pictures],
        )
        goal = goals.get(code)
        result.append(
            _asset_magic(asset, classes[code], goal if _fits(goal, currency) else None, today)
        )
    return result


def load_goals(repo: AssetGoalRepository, user_id: uuid.UUID) -> dict[str, Goal]:
    grouped: dict[str, Goal] = {}
    for row in repo.list_rows(user_id):
        known = grouped.get(row.ticker)
        steps = (*known.steps, row.target) if known else (row.target,)
        grouped[row.ticker] = Goal(Currency(row.currency), GoalKind(row.kind), steps)
    return grouped


@dataclass(frozen=True, slots=True)
class GoalChange:
    tickers: Sequence[str]
    kind: GoalKind
    steps: Sequence[Decimal]  # vazio apaga


def set_goals(
    ledger_repo: LedgerRepository,
    goal_repo: AssetGoalRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    change: GoalChange,
) -> None:
    codes = _codes(change.tickers)
    steps = validate_steps(change.kind, change.steps) if change.steps else ()
    ledger_repo.lock_user(user_id)  # o histórico não muda entre a conferência e a gravação
    currencies = ledger_repo.currencies_of(user_id, codes)
    if not steps:  # apagar vale também para meta que ficou num código fora do histórico
        saved = load_goals(goal_repo, user_id)
        currencies |= {c: saved[c].currency for c in codes if c in saved and c not in currencies}
    if any(code not in currencies for code in codes):
        raise AssetNotFoundError("Ativo não encontrado na sua carteira.")
    if steps and change.kind is GoalKind.VALUE and len(set(currencies.values())) > 1:
        raise MixedCurrencyGoalError("Meta por valor: escolha ativos de uma moeda só.")
    for code in codes:
        goal_repo.replace(
            user_id, code, currency=currencies[code].value, kind=change.kind.value, steps=steps
        )
    label = "Meta por ativo definida: " if steps else "Meta por ativo removida: "
    detail = label + ", ".join(codes)
    if len(detail) > _AUDIT_DETAIL_MAX:
        detail = detail[: _AUDIT_DETAIL_MAX - 1] + "…"
    audit.record(user_id, "asset.goals_set" if steps else "asset.goals_cleared", detail)


def _codes(tickers: Sequence[str]) -> list[str]:
    if not 1 <= len(tickers) <= MAX_TICKERS:
        raise InvalidTransactionError(f"Escolha de 1 a {MAX_TICKERS} ativos.")
    codes = [normalize_ticker(raw) for raw in tickers]
    if len(set(codes)) != len(codes):
        raise InvalidTransactionError("Há um ativo repetido na lista.")
    return sorted(codes)


def _fits(goal: Goal | None, currency: Currency) -> bool:
    """Meta por valor só vale na moeda em que foi definida."""
    return goal is None or goal.kind is GoalKind.QUANTITY or goal.currency == currency


def _quantity_in(picture: Mapping[str, Position], ticker: str) -> Decimal:
    position = picture.get(ticker)
    return Decimal(0) if position is None else position.quantity


def _events_by_asset(
    events: Sequence[IncomeEvent],
) -> dict[tuple[str, Currency], list[IncomeEvent]]:
    result: dict[tuple[str, Currency], list[IncomeEvent]] = {}
    for event in events:
        result.setdefault((event.ticker, event.amount.currency), []).append(event)
    return result


def _asset_magic(
    asset: _Asset, asset_class: AssetClass, goal: Goal | None, today: date
) -> AssetMagic:
    price, source = asset.price
    bases = income_bases(asset.events, today=today, quantity_now=asset.quantity)
    monthly = monthly_income(asset.events, today=today, quantity_now=asset.quantity)
    progress = (
        None
        if goal is None
        else goal_progress(
            goal.kind, goal.steps, quantity=asset.quantity, value=asset.value, price=price
        )
    )
    return AssetMagic(
        ticker=asset.ticker,
        currency=asset.currency,
        asset_class=asset_class,
        quantity=asset.quantity,
        price=price,
        price_source=source,
        months_paid=bases.months_paid,
        last_paid_on=bases.last_paid_on,
        year_average=_basis(bases.year_average, asset),
        twelve_months=_basis(bases.twelve_months, asset),
        last_payment=_basis(bases.last_payment, asset),
        months=tuple(
            _month(item, quantity, price)
            for item, quantity in zip(monthly, asset.month_quantities, strict=True)
        ),
        goal=progress,
    )


def _basis(base: IncomeBase | None, asset: _Asset) -> BasisView | None:
    if base is None:
        return None
    price, _ = asset.price
    needed = None if price is None else magic_number(price.amount, base.total, base.periods)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        income = Money(base.total * asset.quantity / base.periods, asset.currency)
        if price is None or needed is None:
            return BasisView(base.per_period, None, None, None, income, None)
        missing = max(Decimal(needed) - asset.quantity, Decimal(0))
        level = magic_level(asset.quantity, needed)
        following = next_level(level)
        milestone = next_round_level(level)
        return BasisView(
            income_per_unit=base.per_period,
            magic_number=needed,
            missing_quantity=missing,
            missing_cost=price * missing,
            income=income,
            progress_pct=asset.quantity / needed * _HUNDRED,
            level=level,
            next_level=_step(following, needed, asset.quantity, price),
            round_level=(
                None if milestone == following else _step(milestone, needed, asset.quantity, price)
            ),
        )


def _step(level: int, magic: int, quantity: Decimal, price: Money) -> LevelStep:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        target = Decimal(level * magic)
        missing = max(target - quantity, Decimal(0))
        return LevelStep(
            level=level,
            quantity=target,
            missing_quantity=missing,
            missing_cost=price * missing,
            progress_pct=quantity / target * _HUNDRED,
        )


def _month(item: MonthIncome, quantity: Decimal, price: Money | None) -> MonthView:
    average = item.average
    needed = (
        None
        if average is None or price is None
        else magic_number(price.amount, average.total, average.periods)
    )
    return MonthView(
        month=item.month,
        income_per_unit=item.per_unit,
        average_per_unit=None if average is None else average.per_period,
        magic_number=needed,
        quantity=quantity,
    )
