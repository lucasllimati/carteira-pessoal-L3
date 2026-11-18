"""Classes de ativo, metas por classe e o plano de aporte.

- A classe de cada ativo é a escolhida pela pessoa (tabela `assets`) ou, sem escolha,
  a sugestão do domínio. Uma escolha que não combina com a moeda do ativo é ignorada.
- Metas valem por moeda (reais e dólares são patrimônios separados, sem câmbio).
- O plano de aporte usa o valor atual estimado (mercado quando há cotação, senão custo).
- Investimentos acompanhados pelo valor (renda fixa, cripto, conta...) entram nas
  classes e no plano pelo valor atual (`extra`); os da reserva de emergência, não.
"""

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal, localcontext

from carteira.adapters.persistence.repositories import (
    AllocationRepository,
    AssetRepository,
    AuditRepository,
    LedgerRepository,
)
from carteira.domain.errors import DomainError
from carteira.domain.ledger import normalize_ticker
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.classes import (
    AssetClass,
    classes_for,
    require_class_for_currency,
    suggest_asset_class,
)
from carteira.domain.portfolio.rebalance import plan_contribution, validate_targets
from carteira.domain.portfolio.valuation import ValuedPosition

_HUNDRED = Decimal(100)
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


@dataclass(frozen=True, slots=True)
class ClassValue:
    """Valor de algo fora das posições (investimento acompanhado pelo valor)."""

    currency: Currency
    asset_class: AssetClass
    current_value: Money
    total_cost: Money


@dataclass(frozen=True, slots=True)
class PlanItem:
    asset_class: AssetClass
    amount: Money
    current_value: Money
    target_pct: Decimal
    after_pct: Decimal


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
            slices.append(
                ClassSlice(
                    currency=currency,
                    asset_class=asset_class,
                    current_value=value,
                    total_cost=costs.get((currency, asset_class), Money.zero(currency)),
                    weight_pct=value.amount / total * _HUNDRED if total > 0 else Decimal(0),
                    target_pct=targets.get(currency, {}).get(asset_class),
                    positions=counts.get((currency, asset_class), 0),
                )
            )
    return slices


def _display_order(key: tuple[Currency, AssetClass]) -> tuple[str, int]:
    currency, asset_class = key
    return (currency.value, classes_for(currency).index(asset_class))


def contribution_plan(
    valued: Iterable[ValuedPosition],
    classes: Mapping[str, AssetClass],
    targets: Mapping[AssetClass, Decimal],
    contribution: Money,
    extra: Iterable[ClassValue] = (),
) -> list[PlanItem]:
    if not targets:
        raise MissingTargetsError("Defina as metas desta moeda antes de planejar o aporte.")
    currency = contribution.currency
    current: dict[AssetClass, Money] = {}
    for item in valued:
        if item.position.total_cost.currency != currency:
            continue
        asset_class = classes[item.position.ticker]
        current[asset_class] = current.get(asset_class, Money.zero(currency)) + item.current_value
    for other in extra:
        if other.currency == currency:
            current[other.asset_class] = (
                current.get(other.asset_class, Money.zero(currency)) + other.current_value
            )
    plan = plan_contribution(current, targets, contribution)
    zero = Money.zero(currency)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        total_after = sum((m.amount for m in current.values()), Decimal(0)) + contribution.amount
        return [
            PlanItem(
                asset_class=asset_class,
                amount=amount,
                current_value=current.get(asset_class, zero),
                target_pct=targets[asset_class],
                after_pct=(current.get(asset_class, zero).amount + amount.amount)
                / total_after
                * _HUNDRED,
            )
            for asset_class, amount in plan.items()
        ]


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
