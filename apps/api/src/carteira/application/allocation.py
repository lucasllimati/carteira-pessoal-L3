"""Classes de ativo, metas por classe e o plano de aporte.

- A classe de cada ativo é a escolhida pela pessoa (tabela `assets`) ou, sem escolha,
  a sugestão do domínio. Uma escolha que não combina com a moeda do ativo é ignorada.
- Metas valem por moeda (reais e dólares são patrimônios separados, sem câmbio).
- O plano de aporte usa o valor atual estimado (mercado quando há cotação, senão custo).
- Investimentos acompanhados pelo valor (renda fixa, cripto, conta...) entram nas
  classes e no plano pelo valor atual (`extra`); os da reserva de emergência, não.
- Com metas por ativo na classe, o valor da classe no plano é dividido entre os
  ativos pelo que falta para cada um; ativos acima do preço teto (com cotação) ficam
  de fora, e também os com preço teto sem cotação quando as cotações foram pedidas
  (sem saber o preço, não dá para garantir que estão abaixo do teto).
- O limite por ativo que a pessoa escolheu (`TickerSplit.asset_limit`, % do valor da moeda)
  também tira do 2º nível o ativo que já passou dele: comprar mais só o concentraria.
  "Passou" é peso estritamente maior que o limite, a mesma regra da tela; o peso usa o
  valor atual estimado sobre a carteira inteira da moeda (bolsa, renda fixa e outros, sem a
  reserva), como `weight_pct` de `GET /portfolio`. Não
  limita quanto um ativo abaixo do limite pode receber (o aporte pode levá-lo além).
- Quantidade sugerida = valor ÷ cotação, para baixo, só em reais (no exterior a
  corretora costuma aceitar fração, então fica só o valor). O que sobra abaixo de uma
  cota não é redistribuído: fica como sobra do aporte.
"""

import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from decimal import ROUND_DOWN, Decimal, localcontext

from carteira.adapters.persistence.repositories import (
    AllocationRepository,
    AssetRepository,
    AuditRepository,
    LedgerRepository,
)
from carteira.domain.errors import DomainError
from carteira.domain.ledger import normalize_ticker
from carteira.domain.market import Quote
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.classes import (
    AssetClass,
    classes_for,
    require_class_for_currency,
    suggest_asset_class,
)
from carteira.domain.portfolio.rebalance import (
    plan_contribution,
    split_by_weights,
    validate_targets,
)
from carteira.domain.portfolio.valuation import ValuedPosition, allocation_weights

_HUNDRED = Decimal(100)
_MIN_PRICE = Decimal("0.00000001")  # escala do preço no banco; abaixo disso, cotação suspeita
CLASS_LABEL = {
    AssetClass.ACOES: "Ações",
    AssetClass.FIIS: "FIIs",
    AssetClass.ETFS: "ETFs",
    AssetClass.BDRS: "BDRs",
    AssetClass.STOCKS: "Stocks",
    AssetClass.ETFS_EXTERIOR: "ETFs exterior",
    AssetClass.REITS: "REITs",
    AssetClass.RENDA_FIXA: "Renda fixa",
    AssetClass.TESOURO: "Tesouro Direto",
    AssetClass.FUNDOS: "Fundos",
    AssetClass.CRIPTO: "Cripto",
    AssetClass.CAIXA: "Saldo em conta",
    AssetClass.OUTROS: "Outros",
}
CURRENCY_LABEL = {Currency.BRL: "reais", Currency.USD: "dólares"}

type Targets = dict[Currency, dict[AssetClass, Decimal]]


class AssetNotFoundError(DomainError):
    """Ativo nunca negociado por este usuário."""


class MissingTargetsError(DomainError):
    """Plano de aporte pedido sem metas definidas para a moeda."""


@dataclass(frozen=True, slots=True)
class ClassSlice:
    currency: Currency
    asset_class: AssetClass
    current_value: Money
    total_cost: Money
    weight_pct: Decimal
    target_pct: Decimal | None
    positions: int
    # Quanto falta (+) ou sobra (-) para a classe chegar à meta, no valor de hoje.
    target_gap: Money | None = None


@dataclass(frozen=True, slots=True)
class ClassValue:
    """Valor de algo fora das posições (investimento acompanhado pelo valor)."""

    currency: Currency
    asset_class: AssetClass
    current_value: Money
    total_cost: Money


@dataclass(frozen=True, slots=True)
class TickerPlanItem:
    ticker: str
    amount: Money
    current_value: Money
    target_pct: Decimal
    price: Money | None
    quantity: Decimal | None


@dataclass(frozen=True, slots=True)
class PlanItem:
    asset_class: AssetClass
    amount: Money
    current_value: Money
    target_pct: Decimal
    after_pct: Decimal
    has_ticker_targets: bool = False
    tickers: tuple[TickerPlanItem, ...] = ()
    above_ceiling: tuple[str, ...] = ()
    # Com preço teto, sem cotação agora (só quando as cotações foram pedidas).
    unpriced: tuple[str, ...] = ()
    # Já passaram do limite por ativo da pessoa: ficam de fora da divisão.
    over_asset_limit: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class TickerSplit:
    """Metas por ativo da moeda do aporte, preços teto e cotações para o 2º nível."""

    targets: Mapping[AssetClass, Mapping[str, Decimal]]
    ceilings: Mapping[str, Money]
    quotes: Mapping[str, Quote]
    quotes_requested: bool = False
    # Limite por ativo (% da carteira da moeda); `None` = a pessoa não escolheu.
    asset_limit: Decimal | None = None


@dataclass(frozen=True, slots=True)
class _ClassSplit:
    tickers: tuple[TickerPlanItem, ...] = ()
    above_ceiling: tuple[str, ...] = ()
    unpriced: tuple[str, ...] = ()
    over_asset_limit: tuple[str, ...] = ()


def resolve_classes(
    holdings: Iterable[tuple[str, Currency]], overrides: Mapping[str, str]
) -> dict[str, AssetClass]:
    resolved: dict[str, AssetClass] = {}
    for ticker, currency in holdings:
        chosen = overrides.get(ticker)
        if chosen is not None and AssetClass(chosen) in classes_for(currency):
            resolved[ticker] = AssetClass(chosen)
        else:
            resolved[ticker] = suggest_asset_class(ticker, currency)
    return resolved


def parse_targets(raw: Mapping[str, Mapping[str, Decimal]]) -> Targets:
    return {
        Currency(currency): {AssetClass(name): value for name, value in values.items()}
        for currency, values in raw.items()
    }


def class_breakdown(
    valued: Iterable[ValuedPosition],
    classes: Mapping[str, AssetClass],
    targets: Targets,
    extra: Iterable[ClassValue] = (),
) -> list[ClassSlice]:
    current: dict[tuple[Currency, AssetClass], Money] = {}
    costs: dict[tuple[Currency, AssetClass], Money] = {}
    counts: dict[tuple[Currency, AssetClass], int] = {}
    totals: dict[Currency, Money] = {}
    for item in valued:
        currency = item.position.total_cost.currency
        key = (currency, classes[item.position.ticker])
        zero = Money.zero(currency)
        current[key] = current.get(key, zero) + item.current_value
        costs[key] = costs.get(key, zero) + item.position.total_cost
        counts[key] = counts.get(key, 0) + 1
        totals[currency] = totals.get(currency, zero) + item.current_value
    for other in extra:
        key = (other.currency, other.asset_class)
        zero = Money.zero(other.currency)
        current[key] = current.get(key, zero) + other.current_value
        costs[key] = costs.get(key, zero) + other.total_cost
        counts[key] = counts.get(key, 0) + 1
        totals[other.currency] = totals.get(other.currency, zero) + other.current_value
    for currency, values in targets.items():
        for asset_class in values:
            current.setdefault((currency, asset_class), Money.zero(currency))
    slices: list[ClassSlice] = []
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for currency, asset_class in sorted(current, key=_display_order):
            total = totals.get(currency, Money.zero(currency)).amount
            value = current[(currency, asset_class)]
            target = targets.get(currency, {}).get(asset_class)
            slices.append(
                ClassSlice(
                    currency=currency,
                    asset_class=asset_class,
                    current_value=value,
                    total_cost=costs.get((currency, asset_class), Money.zero(currency)),
                    weight_pct=value.amount / total * _HUNDRED if total > 0 else Decimal(0),
                    target_pct=target,
                    positions=counts.get((currency, asset_class), 0),
                    target_gap=None
                    if target is None
                    else Money(total * target / _HUNDRED, currency) - value,
                )
            )
    return slices


def _display_order(key: tuple[Currency, AssetClass]) -> tuple[str, int]:
    currency, asset_class = key
    return (currency.value, classes_for(currency).index(asset_class))


def contribution_plan(  # noqa: PLR0917 - carteira, metas e o 2º nível opcional
    valued: Iterable[ValuedPosition],
    classes: Mapping[str, AssetClass],
    targets: Mapping[AssetClass, Decimal],
    contribution: Money,
    extra: Iterable[ClassValue] = (),
    split: TickerSplit | None = None,
) -> list[PlanItem]:
    if not targets:
        raise MissingTargetsError("Defina as metas desta moeda antes de planejar o aporte.")
    currency = contribution.currency
    mine = [item for item in valued if item.position.total_cost.currency == currency]
    others = [item for item in extra if item.currency == currency]
    current: dict[AssetClass, Money] = {}
    for item in mine:
        asset_class = classes[item.position.ticker]
        current[asset_class] = current.get(asset_class, Money.zero(currency)) + item.current_value
    for other in others:
        current[other.asset_class] = (
            current.get(other.asset_class, Money.zero(currency)) + other.current_value
        )
    plan = plan_contribution(current, targets, contribution)
    zero = Money.zero(currency)
    split = split or TickerSplit(targets={}, ceilings={}, quotes={})
    over_limit = _over_asset_limit(mine, others, split.asset_limit)
    items: list[PlanItem] = []
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        total_after = sum((m.amount for m in current.values()), Decimal(0)) + contribution.amount
        for asset_class, amount in plan.items():
            second = _split_class(asset_class, amount, mine, classes, split, over_limit)
            items.append(
                PlanItem(
                    asset_class=asset_class,
                    amount=amount,
                    current_value=current.get(asset_class, zero),
                    target_pct=targets[asset_class],
                    after_pct=(current.get(asset_class, zero).amount + amount.amount)
                    / total_after
                    * _HUNDRED,
                    has_ticker_targets=bool(split.targets.get(asset_class)),
                    tickers=second.tickers,
                    above_ceiling=second.above_ceiling,
                    unpriced=second.unpriced,
                    over_asset_limit=second.over_asset_limit,
                )
            )
    return items


def _split_class(  # noqa: PLR0917 - a classe, a carteira e quem já passou do limite
    asset_class: AssetClass,
    amount: Money,
    valued: Sequence[ValuedPosition],
    classes: Mapping[str, AssetClass],
    split: TickerSplit,
    heavy: Collection[str],
) -> _ClassSplit:
    """2º nível: o valor da classe entre os ativos com meta (ativos sem meta = meta 0)."""
    targets = split.targets.get(asset_class)
    if not targets or amount.amount <= 0:
        return _ClassSplit()
    currency = amount.currency
    current = {ticker: Money.zero(currency) for ticker in targets}
    for item in valued:
        if classes[item.position.ticker] == asset_class:
            current[item.position.ticker] = item.current_value
    prices = {
        ticker: quote.price
        for ticker, quote in split.quotes.items()
        if ticker in targets
        and quote.price.currency == currency
        and quote.price.amount >= _MIN_PRICE
    }
    above = tuple(
        sorted(t for t in targets if _above_ceiling(prices.get(t), split.ceilings.get(t)))
    )
    unpriced = (
        tuple(sorted(t for t in targets if t in split.ceilings and t not in prices))
        if split.quotes_requested
        else ()
    )
    over_limit = tuple(sorted(set(targets) & set(heavy)))
    eligible = set(targets) - set(above) - set(unpriced) - set(over_limit)
    amounts = split_by_weights(current, targets, amount, eligible=eligible)
    ordered = sorted(amounts.items(), key=lambda pair: (-pair[1].amount, pair[0]))
    return _ClassSplit(
        tickers=tuple(
            TickerPlanItem(
                ticker=ticker,
                amount=value,
                current_value=current[ticker],
                target_pct=targets[ticker],
                price=prices.get(ticker),
                quantity=_quantity(value, prices.get(ticker)),
            )
            for ticker, value in ordered
        ),
        above_ceiling=above,
        unpriced=unpriced,
        over_asset_limit=over_limit,
    )


def _over_asset_limit(
    valued: Sequence[ValuedPosition], others: Iterable[ClassValue], limit: Decimal | None
) -> frozenset[str]:
    """Os ativos cujo peso na carteira inteira da moeda já passou do limite por ativo."""
    if limit is None:
        return frozenset()
    weights = allocation_weights(valued, (other.current_value for other in others))
    return frozenset(ticker for ticker, weight in weights.items() if weight > limit)


def _above_ceiling(price: Money | None, ceiling: Money | None) -> bool:
    if price is None or ceiling is None or price.currency != ceiling.currency:
        return False
    return price.amount > ceiling.amount


def _quantity(amount: Money, price: Money | None) -> Decimal | None:
    if price is None or amount.currency != Currency.BRL:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return (amount.amount / price.amount).to_integral_value(rounding=ROUND_DOWN)


def set_asset_class(
    ledger_repo: LedgerRepository,
    asset_repo: AssetRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    *,
    ticker: str,
    asset_class: AssetClass,
) -> None:
    code = normalize_ticker(ticker)
    ledger_repo.lock_user(user_id)  # sem corrida com uma troca de código (ADR 0013)
    currency = ledger_repo.currency_of(user_id, code)
    if currency is None:
        raise AssetNotFoundError("Ativo não encontrado na sua carteira.")
    require_class_for_currency(asset_class, currency)
    asset_repo.set_class(user_id, code, asset_class.value)
    audit.record(user_id, "asset.class_changed", f"{code}: {CLASS_LABEL[asset_class]}")


def reset_asset_class(
    ledger_repo: LedgerRepository,
    asset_repo: AssetRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    ticker: str,
) -> None:
    code = normalize_ticker(ticker)
    ledger_repo.lock_user(user_id)
    if ledger_repo.currency_of(user_id, code) is None:
        raise AssetNotFoundError("Ativo não encontrado na sua carteira.")
    asset_repo.clear_class(user_id, code)
    audit.record(user_id, "asset.class_reset", f"{code}: classe sugerida")


def set_targets(  # noqa: PLR0917 - repositórios + dados da mudança
    ledger_repo: LedgerRepository,
    allocation_repo: AllocationRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    currency: Currency,
    targets: Mapping[AssetClass, Decimal],
) -> None:
    """Troca as metas da moeda; metas vazias apagam as metas da moeda."""
    if targets:
        for asset_class in targets:
            require_class_for_currency(asset_class, currency)
        validate_targets(targets)
    ledger_repo.lock_user(user_id)  # dois envios ao mesmo tempo não colidem na PK
    allocation_repo.replace_targets(
        user_id, currency.value, {c.value: value for c, value in targets.items()}
    )
    audit.record(user_id, "targets.updated", f"Metas em {CURRENCY_LABEL[currency]}")
