"""Preço teto e meta por ativo dentro da classe.

- Só ativos que a pessoa já negociou (como a troca de classe): o teto fica na moeda
  do ativo.
- As metas por ativo de uma classe somam 100% e são trocadas de uma vez (vazio
  apaga). Cada ativo precisa estar naquela classe e moeda agora.
- A meta guarda a classe: se a pessoa trocar a classe do ativo depois, a meta antiga
  deixa de valer (o plano divide pelos pesos que sobraram).
- Toda mudança trava o usuário antes de validar (o ledger não muda no meio, e teto e
  metas da mesma linha não se atropelam). Ativo que sai do histórico (desfazer
  importação, excluir lançamento) leva junto o teto e a meta dele.
"""

import uuid
from collections.abc import Iterable, Mapping, Set
from dataclasses import dataclass
from decimal import Decimal

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    AssetSettingsRepository,
    AuditRepository,
    LedgerRepository,
)
from carteira.application.allocation import (
    CURRENCY_LABEL,
    AssetNotFoundError,
    audit_label,
    class_label,
    load_classes,
    resolve_keys,
)
from carteira.domain.errors import DomainError, InvalidTransactionError
from carteira.domain.ledger import normalize_ticker
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass, require_class_for_currency
from carteira.domain.portfolio.custom_classes import ClassKey, PersonClasses
from carteira.domain.portfolio.rebalance import validate_targets

_PRICE_STEP = Decimal("0.00000001")
_MAX_PRICE = Decimal(10) ** 12  # NUMERIC(20, 8): 12 dígitos inteiros

type TickerTargets = dict[tuple[Currency, ClassKey], dict[str, Decimal]]


class TickerOutsideClassError(DomainError):
    """Meta por ativo para um ativo que não está naquela classe e moeda."""


@dataclass(frozen=True, slots=True)
class AssetSettings:
    ticker: str
    currency: Currency
    ceiling: Money | None
    target_class: ClassKey | None
    target_pct: Decimal | None


def load_settings(
    repo: AssetSettingsRepository, user_id: uuid.UUID, classes: PersonClasses
) -> list[AssetSettings]:
    result: list[AssetSettings] = []
    for row in repo.list_rows(user_id):
        currency = Currency(row.currency)
        target_class: ClassKey | None = None
        if row.target_custom_class_id is not None:
            target_class = classes.custom.get(row.target_custom_class_id)
        elif row.target_class is not None:
            target_class = AssetClass(row.target_class)
        result.append(
            AssetSettings(
                ticker=row.ticker,
                currency=currency,
                ceiling=None if row.ceiling_price is None else Money(row.ceiling_price, currency),
                target_class=target_class,
                target_pct=None if target_class is None else row.target_pct,
            )
        )
    return result


def ceilings(settings: Iterable[AssetSettings]) -> dict[str, Money]:
    return {s.ticker: s.ceiling for s in settings if s.ceiling is not None}


def ticker_targets(
    settings: Iterable[AssetSettings],
    classes: PersonClasses,
    known: Set[str] | None = None,
) -> TickerTargets:
    """Metas por ativo que valem agora: as da classe em que o ativo está hoje e, com
    `known`, só de ativos que ainda estão no histórico."""
    with_target = [
        s
        for s in settings
        if s.target_class is not None
        and s.target_pct is not None
        and (known is None or s.ticker in known)
    ]
    current = resolve_keys(((s.ticker, s.currency) for s in with_target), classes)
    result: TickerTargets = {}
    for item in with_target:
        if item.target_class is None or item.target_pct is None:  # pragma: no cover - filtrado
            continue
        if current[item.ticker] == item.target_class:
            result.setdefault((item.currency, item.target_class), {})[item.ticker] = item.target_pct
    return result


_AUDIT_DETAIL_MAX = 200


def forget_orphans(
    ledger_repo: LedgerRepository, audit: AuditRepository, user_id: uuid.UUID
) -> None:
    """Fim de desfazer importação ou excluir/editar lançamento ou evento: teto, metas na
    classe e metas por ativo de quem saiu do histórico saem também, e o cadastro (setor,
    segmento, gestora) dos que não estão em nenhuma carteira da pessoa; tudo na auditoria
    (sem valores)."""
    for action, label, dropped in (
        (
            "asset.settings_dropped",
            "Preço teto e metas removidos: ",
            ledger_repo.drop_orphan_asset_settings(user_id),
        ),
        (
            "asset.goals_dropped",
            "Metas removidas: ",
            ledger_repo.drop_orphan_asset_goals(user_id),
        ),
        (
            "asset.profiles_dropped",
            "Cadastro removido: ",
            ledger_repo.drop_orphan_profiles(user_id),
        ),
    ):
        if not dropped:
            continue
        detail = label + ", ".join(dropped)
        if len(detail) > _AUDIT_DETAIL_MAX:
            detail = detail[: _AUDIT_DETAIL_MAX - 1] + "…"
        audit.record(user_id, action, detail)


def set_ceiling(  # noqa: PLR0917 - repositórios + dados da mudança
    ledger_repo: LedgerRepository,
    settings_repo: AssetSettingsRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    ticker: str,
    price: Decimal,
) -> Money:
    code = normalize_ticker(ticker)
    if not price.is_finite() or not 0 < price < _MAX_PRICE or price != price.quantize(_PRICE_STEP):
        raise InvalidTransactionError("Informe um preço teto positivo, com até 8 casas decimais.")
    ledger_repo.lock_user(user_id)
    currency = ledger_repo.currency_of(user_id, code)
    if currency is None:
        raise AssetNotFoundError("Ativo não encontrado na sua carteira.")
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
    ledger_repo.lock_user(user_id)
    had = settings_repo.clear_ceiling(user_id, code)
    # Sem teto e fora do histórico: 404. Com teto, sai mesmo de ativo que já saiu.
    if not had and ledger_repo.currency_of(user_id, code) is None:
        raise AssetNotFoundError("Ativo não encontrado na sua carteira.")
    audit.record(user_id, "asset.ceiling_cleared", f"{code}: sem preço teto")


@dataclass(frozen=True, slots=True)
class TickerTargetsChange:
    currency: Currency
    asset_class: AssetClass
    targets: Mapping[str, Decimal]
    custom_class_id: uuid.UUID | None = None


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
    ledger_repo.lock_user(user_id)  # o ledger não muda entre a validação e a gravação
    currencies = ledger_repo.currencies_of(user_id, targets)
    for code in targets:
        if currencies.get(code) != currency:
            raise TickerOutsideClassError(
                f"{code} não está na sua carteira em {CURRENCY_LABEL[currency]}."
            )
    classes = load_classes(asset_repo, user_id)
    wanted: ClassKey = asset_class
    if change.custom_class_id is not None:
        wanted = classes.require(change.custom_class_id, asset_class, currency)
    current = resolve_keys(((code, currency) for code in targets), classes)
    for code in targets:
        if current[code] != wanted:
            raise TickerOutsideClassError(
                f"{code} está em {class_label(current[code])}: troque a classe dele antes."
            )
    settings_repo.replace_targets(
        user_id,
        currency=currency.value,
        asset_class=asset_class.value,
        targets=targets,
        custom_class_id=change.custom_class_id,
    )
    audit.record(user_id, "targets.tickers_updated", f"Metas por ativo em {audit_label(wanted)}")


def _normalized(targets: Mapping[str, Decimal]) -> dict[str, Decimal]:
    result: dict[str, Decimal] = {}
    for raw, value in targets.items():
        code = normalize_ticker(raw)
        if code in result:
            raise InvalidTransactionError(f"{code} aparece duas vezes nas metas.")
        result[code] = value
    return result
