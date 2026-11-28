"""Cadastro dos ativos para a distribuição da carteira (plano 2026-11-28-asset-distribution).

- `list_profiles`: cada ativo do ledger da carteira em uso, com classe, moeda, setor,
  segmento, gestora e a região efetiva (escolhida ou automática).
- `save_profile` / `clear_profile`: o ativo precisa estar na carteira (404 se não);
  textos limpos no domínio; auditoria sem os textos.
- Sugestão da B3 (ADR 0012), em duas pontas com a B3 no meio sem conexão aberta:
  `wanted_companies` (ações e units em reais) e `apply_industries` (preenche só o setor
  e o segmento vazios; o que a pessoa escreveu nunca é trocado).
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass, field

from carteira.adapters.persistence.repositories import (
    AssetProfileRepository,
    AssetRepository,
    AuditRepository,
    LedgerRepository,
)
from carteira.application.allocation import AssetNotFoundError, resolve_classes
from carteira.application.holdings import looks_like_account
from carteira.domain.ledger import LedgerEntry, normalize_ticker
from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.position import build_portfolio
from carteira.domain.portfolio.profile import (
    MAX_MANAGER,
    MAX_SECTOR,
    MAX_SEGMENT,
    IndustryFetch,
    InvalidProfileError,
    Region,
    clean_label,
    default_region,
)

_CODE_LENGTH = 4


@dataclass(frozen=True, slots=True)
class ProfileView:
    ticker: str
    asset_class: AssetClass
    currency: Currency
    sector: str | None
    segment: str | None
    manager: str | None
    region: Region
    region_auto: bool


@dataclass(frozen=True, slots=True)
class SuggestResult:
    filled: int = 0  # ativos que ganharam setor ou segmento
    kept: int = 0  # já tinham os dois: nada mudou
    failed: list[str] = field(default_factory=list)  # códigos que a B3 não devolveu


def _currencies(entries: Sequence[LedgerEntry]) -> dict[str, Currency]:
    """Posições abertas e a moeda delas (a mesma que a web usa na distribuição)."""
    positions = build_portfolio(entries).positions
    return {ticker: position.total_cost.currency for ticker, position in positions.items()}


def _classes(
    ledger: LedgerRepository, assets: AssetRepository, user_id: uuid.UUID
) -> dict[str, tuple[AssetClass, Currency]]:
    currencies = _currencies(ledger.list_ledger(user_id))
    classes = resolve_classes(sorted(currencies.items()), assets.classes(user_id))
    return {ticker: (classes[ticker], currency) for ticker, currency in currencies.items()}


def list_profiles(
    ledger: LedgerRepository,
    assets: AssetRepository,
    profiles: AssetProfileRepository,
    user_id: uuid.UUID,
) -> list[ProfileView]:
    rows = profiles.list_rows(user_id)
    views = []
    for ticker, (asset_class, currency) in sorted(_classes(ledger, assets, user_id).items()):
        row = rows.get(ticker)
        chosen = Region(row.region) if row and row.region else None
        views.append(
            ProfileView(
                ticker=ticker,
                asset_class=asset_class,
                currency=currency,
                sector=row.sector if row else None,
                segment=row.segment if row else None,
                manager=row.manager if row else None,
                region=chosen or default_region(asset_class, currency),
                region_auto=chosen is None,
            )
        )
    return views


def save_profile(
    ledger: LedgerRepository,
    profiles: AssetProfileRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    ticker: str,
    *,
    sector: str | None,
    segment: str | None,
    manager: str | None,
    region: Region | None,
) -> str:
    code = normalize_ticker(ticker)
    texts = {
        "Setor": clean_label(sector, MAX_SECTOR),
        "Segmento": clean_label(segment, MAX_SEGMENT),
        "Gestora": clean_label(manager, MAX_MANAGER),
    }
    for field_name, value in texts.items():
        if value and looks_like_account(value):
            msg = f"{field_name}: não use número de conta, cartão ou CPF."
            raise InvalidProfileError(msg)
    ledger.lock_user(user_id)  # serializa com a sugestão da B3
    if ledger.currency_of(user_id, code) is None:
        raise AssetNotFoundError("Ativo não encontrado na sua carteira.")
    profiles.save(
        user_id,
        code,
        sector=texts["Setor"],
        segment=texts["Segmento"],
        manager=texts["Gestora"],
        region=region.value if region else None,
    )
    audit.record(user_id, "asset.profile_set", f"{code}: cadastro atualizado")
    return code


def clear_profile(
    ledger: LedgerRepository,
    profiles: AssetProfileRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    ticker: str,
) -> None:
    code = normalize_ticker(ticker)
    ledger.lock_user(user_id)
    if ledger.currency_of(user_id, code) is None:
        raise AssetNotFoundError("Ativo não encontrado na sua carteira.")
    if profiles.delete(user_id, code):
        audit.record(user_id, "asset.profile_cleared", f"{code}: cadastro apagado")


def wanted_companies(
    ledger: LedgerRepository, assets: AssetRepository, user_id: uuid.UUID
) -> set[str]:
    """Códigos de 4 letras das ações e units em reais da carteira em uso."""
    return {
        ticker[:_CODE_LENGTH]
        for ticker, (asset_class, currency) in _classes(ledger, assets, user_id).items()
        if asset_class is AssetClass.ACOES and currency is Currency.BRL
    }


def apply_industries(  # noqa: PLR0917 - repositórios e a resposta da B3
    ledger: LedgerRepository,
    assets: AssetRepository,
    profiles: AssetProfileRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    fetched: IndustryFetch,
) -> SuggestResult:
    """Preenche só o setor e o segmento vazios; o resto do cadastro fica como está."""
    rows = profiles.list_rows(user_id)
    filled = kept = 0
    for ticker, (asset_class, currency) in sorted(_classes(ledger, assets, user_id).items()):
        if asset_class is not AssetClass.ACOES or currency is not Currency.BRL:
            continue
        industry = fetched.found.get(ticker[:_CODE_LENGTH])
        if industry is None:
            continue
        row = rows.get(ticker)
        if row and row.sector and row.segment:
            kept += 1
            continue
        profiles.fill_industry(user_id, ticker, sector=industry.sector, segment=industry.segment)
        filled += 1
    if filled:
        audit.record(user_id, "asset.profiles_suggested", f"B3: {filled} ativo(s) com setor")
    return SuggestResult(filled=filled, kept=kept, failed=sorted(fetched.failed))
