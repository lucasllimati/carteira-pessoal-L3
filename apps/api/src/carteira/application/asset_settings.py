"""Preço teto e meta por ativo dentro da classe.

- Só ativos que a pessoa já negociou (como a troca de classe): o teto fica na moeda
  do ativo.
- As metas por ativo de uma classe somam 100% e são trocadas de uma vez (vazio
  apaga). Cada ativo precisa estar naquela classe e moeda agora.
- A meta guarda a classe: se a pessoa trocar a classe do ativo depois, a meta antiga
  deixa de valer (o plano divide pelos pesos que sobraram).
"""

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import Decimal

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    AssetSettingsRepository,
    AuditRepository,
    LedgerRepository,
)
from carteira.application.allocation import (
    CLASS_LABEL,
    CURRENCY_LABEL,
    AssetNotFoundError,
    resolve_classes,
)
from carteira.domain.errors import DomainError, InvalidTransactionError
from carteira.domain.ledger import normalize_ticker
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass, require_class_for_currency
from carteira.domain.portfolio.rebalance import validate_targets

_PRICE_STEP = Decimal("0.00000001")

type TickerTargets = dict[tuple[Currency, AssetClass], dict[str, Decimal]]


class TickerOutsideClassError(DomainError):
    """Meta por ativo para um ativo que não está naquela classe e moeda."""


@dataclass(frozen=True, slots=True)
class AssetSettings:
    ticker: str
    currency: Currency
    ceiling: Money | None
    target_class: AssetClass | None
    target_pct: Decimal | None


def load_settings(repo: AssetSettingsRepository, user_id: uuid.UUID) -> list[AssetSettings]:
    result: list[AssetSettings] = []
    for row in repo.list_rows(user_id):
        currency = Currency(row.currency)
        result.append(
            AssetSettings(
                ticker=row.ticker,
                currency=currency,
                ceiling=None if row.ceiling_price is None else Money(row.ceiling_price, currency),
                target_class=None if row.target_class is None else AssetClass(row.target_class),
                target_pct=row.target_pct,
            )
        )
    return result


def ceilings(settings: Iterable[AssetSettings]) -> dict[str, Money]:
    return {s.ticker: s.ceiling for s in settings if s.ceiling is not None}


def ticker_targets(
    settings: Iterable[AssetSettings], overrides: Mapping[str, str]
) -> TickerTargets:
    """Metas por ativo que valem agora: as da classe em que o ativo está hoje."""
    with_target = [s for s in settings if s.target_class is not None and s.target_pct is not None]
    current = resolve_classes(((s.ticker, s.currency) for s in with_target), overrides)
    result: TickerTargets = {}
    for item in with_target:
        if item.target_class is None or item.target_pct is None:  # pragma: no cover - filtrado
            continue
        if current[item.ticker] == item.target_class:
            result.setdefault((item.currency, item.target_class), {})[item.ticker] = item.target_pct
    return result


def set_ceiling(  # noqa: PLR0917 - repositórios + dados da mudança
    ledger_repo: LedgerRepository,
    settings_repo: AssetSettingsRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    ticker: str,
    price: Decimal,
) -> Money:
    code = normalize_ticker(ticker)
    currency = ledger_repo.currency_of(user_id, code)
    if currency is None:
        raise AssetNotFoundError("Ativo não encontrado na sua carteira.")
    if not price.is_finite() or price <= 0 or price != price.quantize(_PRICE_STEP):
        raise InvalidTransactionError("Informe um preço teto positivo, com até 8 casas decimais.")
    settings_repo.set_ceiling(user_id, code, currency.value, price)
    audit.record(user_id, "asset.ceiling_set", f"{code}: preço teto atualizado")
    return Money(price, currency)


def clear_ceiling(
    ledger_repo: LedgerRepository,
    settings_repo: AssetSettingsRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    ticker: str,
) -> None:
    code = normalize_ticker(ticker)
    if ledger_repo.currency_of(user_id, code) is None:
        raise AssetNotFoundError("Ativo não encontrado na sua carteira.")
    settings_repo.clear_ceiling(user_id, code)
    audit.record(user_id, "asset.ceiling_cleared", f"{code}: sem preço teto")


@dataclass(frozen=True, slots=True)
class TickerTargetsChange:
    currency: Currency
    asset_class: AssetClass
    targets: Mapping[str, Decimal]


def set_ticker_targets(  # noqa: PLR0917 - repositórios + dados da mudança
    ledger_repo: LedgerRepository,
    asset_repo: AssetRepository,
    settings_repo: AssetSettingsRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    change: TickerTargetsChange,
) -> None:
    """Troca as metas por ativo de uma classe; metas vazias apagam as da classe."""
    currency, asset_class = change.currency, change.asset_class
    require_class_for_currency(asset_class, currency)
    targets = _normalized(change.targets)
    if targets:
        validate_targets(targets)
    for code in targets:
        if ledger_repo.currency_of(user_id, code) != currency:
            raise TickerOutsideClassError(
                f"{code} não está na sua carteira em {CURRENCY_LABEL[currency]}."
            )
    current = resolve_classes(((code, currency) for code in targets), asset_repo.classes(user_id))
    for code in targets:
        if current[code] != asset_class:
            raise TickerOutsideClassError(
                f"{code} está em {CLASS_LABEL[current[code]]}: troque a classe dele antes."
            )
    ledger_repo.lock_user(user_id)  # dois envios ao mesmo tempo não colidem na PK
    settings_repo.replace_targets(
        user_id, currency=currency.value, asset_class=asset_class.value, targets=targets
    )
    audit.record(
        user_id, "targets.tickers_updated", f"Metas por ativo em {CLASS_LABEL[asset_class]}"
    )


def _normalized(targets: Mapping[str, Decimal]) -> dict[str, Decimal]:
    result: dict[str, Decimal] = {}
    for raw, value in targets.items():
        code = normalize_ticker(raw)
        if code in result:
            raise InvalidTransactionError(f"{code} aparece duas vezes nas metas.")
        result[code] = value
    return result
