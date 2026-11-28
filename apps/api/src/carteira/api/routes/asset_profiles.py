"""Cadastro dos ativos para a distribuição (plano 2026-11-28-asset-distribution).

- `GET /assets/profiles`: os ativos da carteira em uso com classe, moeda, setor,
  segmento, gestora e região (efetiva e se é automática).
- `PUT /assets/{ticker}/profile` / `DELETE`: grava ou apaga o cadastro (404 se o ativo
  não está na carteira; 422 se o texto tem caractere de controle ou é longo demais).
- `POST /assets/profiles/suggest`: setor e segmento das ações pela B3 (ADR 0012), só no
  que está vazio. Três fases, sem conexão presa durante a B3; uma por pessoa (429).
Sempre do usuário da sessão, com o header anti-CSRF.
"""

import threading
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.market_data.b3_profile import B3ProfileProvider
from carteira.adapters.persistence.db import transaction
from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import (
    AssetProfileRepository,
    AssetRepository,
    AuditRepository,
    LedgerRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    PortfolioHeader,
    asset_profiles,
    assets,
    audit,
    get_session_factory,
    ledger,
    logged_in_user_id,
    require_web_client,
    resolve_portfolio,
)
from carteira.api.report_gate import ReportBusyError, ReportGate, get_profile_suggest_gate
from carteira.application import asset_profiles as cases
from carteira.application.allocation import AssetNotFoundError
from carteira.domain.errors import DomainError
from carteira.domain.portfolio.profile import (
    MAX_MANAGER,
    MAX_SECTOR,
    MAX_SEGMENT,
    IndustryProvider,
    Region,
)

router = APIRouter(tags=["cadastro dos ativos"], dependencies=[Depends(require_web_client)])
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Assets = Annotated[AssetRepository, Depends(assets)]
Profiles = Annotated[AssetProfileRepository, Depends(asset_profiles)]
Audit = Annotated[AuditRepository, Depends(audit)]
RegionName = Literal["nacional", "internacional"]


class ProfileOut(BaseModel):
    ticker: str
    asset_class: str
    currency: str
    sector: str | None
    segment: str | None
    manager: str | None
    region: str
    region_auto: bool


class ProfileIn(BaseModel):
    # Limites folgados aqui; o domínio limpa (espaços) e aplica o limite exato.
    sector: str | None = Field(default=None, max_length=MAX_SECTOR * 2)
    segment: str | None = Field(default=None, max_length=MAX_SEGMENT * 2)
    manager: str | None = Field(default=None, max_length=MAX_MANAGER * 2)
    region: RegionName | None = None  # nulo = automática


class SuggestOut(BaseModel):
    filled: int
    kept: int
    failed: list[str]


def _out(view: cases.ProfileView) -> ProfileOut:
    return ProfileOut(
        ticker=view.ticker,
        asset_class=view.asset_class.value,
        currency=view.currency.value,
        sector=view.sector,
        segment=view.segment,
        manager=view.manager,
        region=view.region.value,
        region_auto=view.region_auto,
    )


@router.get("/assets/profiles")
def list_profiles(
    user_id: CurrentUserId, repo: Ledger, asset_repo: Assets, profile_repo: Profiles
) -> list[ProfileOut]:
    return [_out(v) for v in cases.list_profiles(repo, asset_repo, profile_repo, user_id)]


@router.put("/assets/{ticker}/profile")
def save_profile(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    ticker: str,
    body: ProfileIn,
    user_id: CurrentUserId,
    repo: Ledger,
    asset_repo: Assets,
    profile_repo: Profiles,
    audit_repo: Audit,
) -> ProfileOut:
    try:
        code = cases.save_profile(
            repo,
            profile_repo,
            audit_repo,
            user_id,
            ticker,
            sector=body.sector,
            segment=body.segment,
            manager=body.manager,
            region=Region(body.region) if body.region else None,
        )
    except AssetNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    views = cases.list_profiles(repo, asset_repo, profile_repo, user_id)
    return _out(next(view for view in views if view.ticker == code))


@router.delete("/assets/{ticker}/profile", status_code=status.HTTP_204_NO_CONTENT)
def clear_profile(
    ticker: str, user_id: CurrentUserId, repo: Ledger, profile_repo: Profiles, audit_repo: Audit
) -> Response:
    try:
        cases.clear_profile(repo, profile_repo, audit_repo, user_id, ticker)
    except AssetNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


_PROVIDER: B3ProfileProvider | None = None
_PROVIDER_LOCK = threading.Lock()


def get_industry_provider() -> IndustryProvider:
    """Um por processo, criado na primeira busca (cache compartilhado; substituível)."""
    global _PROVIDER  # noqa: PLW0603 - cliente HTTP, executor e cache reaproveitados
    with _PROVIDER_LOCK:
        if _PROVIDER is None:
            _PROVIDER = B3ProfileProvider()
        return _PROVIDER


def _suggest(
    factory: sessionmaker[Session],
    provider: IndustryProvider,
    user_id: uuid.UUID,
    header: str | None,
) -> cases.SuggestResult:
    """Códigos numa transação curta, B3 sem conexão aberta, gravação numa transação nova
    sob a trava da pessoa (carteira conferida de novo: apagada no meio dá 404)."""
    with transaction(factory) as session:
        portfolio_id = resolve_portfolio(PortfolioRepository(session), user_id, header)
        wanted = cases.wanted_companies(
            LedgerRepository(session, portfolio_id), AssetRepository(session), user_id
        )
    fetched = provider.industries(wanted)
    with transaction(factory) as session:
        LedgerRepository(session, None).lock_user(user_id)
        portfolio_id = resolve_portfolio(PortfolioRepository(session), user_id, header)
        return cases.apply_industries(
            LedgerRepository(session, portfolio_id),
            AssetRepository(session),
            AssetProfileRepository(session),
            AuditRepository(session),
            user_id,
            fetched,
        )


@router.post("/assets/profiles/suggest")
def suggest_profiles(
    user_id: Annotated[uuid.UUID, Depends(logged_in_user_id)],
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    provider: Annotated[IndustryProvider, Depends(get_industry_provider)],
    gate: Annotated[ReportGate, Depends(get_profile_suggest_gate)],
    x_carteira_portfolio: PortfolioHeader = None,
) -> SuggestOut:
    """Setor e segmento das ações da carteira pelas páginas públicas da B3 (só o código
    de 4 letras sai), preenchendo só o que está vazio."""
    try:
        with gate.slot(user_id):
            result = _suggest(factory, provider, user_id, x_carteira_portfolio)
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "A busca na B3 já está rodando."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    return SuggestOut(filled=result.filled, kept=result.kept, failed=result.failed)
