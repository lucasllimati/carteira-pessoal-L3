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
from dataclasses import dataclass
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.market_data.b3_profile import B3ProfileProvider
from carteira.adapters.market_data.cvm_funds import CvmFundProvider
from carteira.adapters.persistence.db import transaction
from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import (
    AssetProfileRepository,
    AssetRepository,
    AuditRepository,
    LedgerRepository,
    TickerAliasRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    DbSession,
    PortfolioHeader,
    asset_profiles,
    assets,
    audit,
    get_session_factory,
    ledger,
    logged_in_user_id,
    person_ledger,
    require_web_client,
    resolve_portfolio,
)
from carteira.api.report_gate import ReportBusyError, ReportGate, get_profile_suggest_gate
from carteira.application import asset_profiles as cases
from carteira.application import ticker_aliases as alias_cases
from carteira.application.allocation import AssetNotFoundError
from carteira.domain.errors import DomainError
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.profile import (
    MAX_ADMINISTRATOR,
    MAX_MANAGER,
    MAX_SECTOR,
    MAX_SEGMENT,
    FundFetch,
    FundRegistryProvider,
    IndustryFetch,
    IndustryProvider,
    Region,
)

router = APIRouter(tags=["cadastro dos ativos"], dependencies=[Depends(require_web_client)])
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Assets = Annotated[AssetRepository, Depends(assets)]
Profiles = Annotated[AssetProfileRepository, Depends(asset_profiles)]
Audit = Annotated[AuditRepository, Depends(audit)]
# Pessoa inteira (sem carteira): a troca de código vale em todas as carteiras.
PersonLedger = Annotated[LedgerRepository, Depends(person_ledger)]
RegionName = Literal["nacional", "internacional"]


class ProfileOut(BaseModel):
    ticker: str
    asset_class: str
    currency: str
    sector: str | None
    segment: str | None
    manager: str | None
    administrator: str | None
    region: str
    region_auto: bool


class ProfileIn(BaseModel):
    # Limites folgados aqui; o domínio limpa (espaços) e aplica o limite exato.
    sector: str | None = Field(default=None, max_length=MAX_SECTOR * 2)
    segment: str | None = Field(default=None, max_length=MAX_SEGMENT * 2)
    manager: str | None = Field(default=None, max_length=MAX_MANAGER * 2)
    administrator: str | None = Field(default=None, max_length=MAX_ADMINISTRATOR * 2)
    region: RegionName | None = None  # nulo = automática

    def to_input(self, ticker: str) -> cases.ProfileInput:
        return cases.ProfileInput(
            ticker=ticker,
            sector=self.sector,
            segment=self.segment,
            manager=self.manager,
            administrator=self.administrator,
            region=Region(self.region) if self.region else None,
        )


class ProfileItemIn(ProfileIn):
    ticker: str = Field(min_length=1, max_length=12)


class ProfilesIn(BaseModel):
    items: list[ProfileItemIn] = Field(max_length=cases.MAX_BATCH)


class SuggestOut(BaseModel):
    filled: int  # ações com setor e segmento novos (B3)
    kept: int
    failed: list[str]
    funds_filled: int = 0  # FIIs com gestora e administrador novos (CVM)
    funds_kept: int = 0
    funds_failed: list[str] = []
    fund_types_filled: int = 0  # FIIs com tipo e segmento novos (lista fixa)


def _out(view: cases.ProfileView) -> ProfileOut:
    return ProfileOut(
        ticker=view.ticker,
        asset_class=view.asset_class.value,
        currency=view.currency.value,
        sector=view.sector,
        segment=view.segment,
        manager=view.manager,
        administrator=view.administrator,
        region=view.region.value,
        region_auto=view.region_auto,
    )


@router.get("/assets/profiles")
def list_profiles(
    user_id: CurrentUserId, repo: Ledger, asset_repo: Assets, profile_repo: Profiles
) -> list[ProfileOut]:
    return [_out(v) for v in cases.list_profiles(repo, asset_repo, profile_repo, user_id)]


@router.put("/assets/profiles")
def save_profiles(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: ProfilesIn,
    user_id: CurrentUserId,
    repo: Ledger,
    asset_repo: Assets,
    profile_repo: Profiles,
    audit_repo: Audit,
) -> list[ProfileOut]:
    """Salva vários ativos de uma vez, tudo ou nada (o botão "Salvar alterações")."""
    try:
        cases.save_profiles(
            repo,
            profile_repo,
            audit_repo,
            user_id,
            [item.to_input(item.ticker) for item in body.items],
        )
    except AssetNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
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
        code = cases.save_profile(repo, profile_repo, audit_repo, user_id, body.to_input(ticker))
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


_REGISTRY: CvmFundProvider | None = None


def get_fund_registry() -> FundRegistryProvider:
    """Um por processo: o índice da CVM (dois arquivos públicos) vale por um dia."""
    global _REGISTRY  # noqa: PLW0603 - índice baixado reaproveitado
    with _PROVIDER_LOCK:
        if _REGISTRY is None:
            _REGISTRY = CvmFundProvider()
        return _REGISTRY


def get_industry_provider() -> IndustryProvider:
    """Um por processo, criado na primeira busca (cache compartilhado; substituível)."""
    global _PROVIDER  # noqa: PLW0603 - cliente HTTP, executor e cache reaproveitados
    with _PROVIDER_LOCK:
        if _PROVIDER is None:
            _PROVIDER = B3ProfileProvider()
        return _PROVIDER


@dataclass(frozen=True, slots=True)
class _Suggested:
    companies: cases.SuggestResult
    funds: tuple[int, int]
    funds_failed: list[str]
    fund_types: int = 0


def _suggest(
    factory: sessionmaker[Session],
    providers: tuple[IndustryProvider, FundRegistryProvider],
    user_id: uuid.UUID,
    header: str | None,
    *,
    only_funds: bool,
) -> _Suggested:
    """Códigos numa transação curta, B3 e CVM sem conexão aberta, gravação numa transação
    nova sob a trava da pessoa (carteira conferida de novo: apagada no meio dá 404)."""
    industry, registry = providers
    with transaction(factory) as session:
        portfolio_id = resolve_portfolio(PortfolioRepository(session), user_id, header)
        ledger_repo = LedgerRepository(session, portfolio_id)
        companies = cases.wanted_codes(
            ledger_repo, AssetRepository(session), user_id, AssetClass.ACOES
        )
        funds = cases.funds_lacking_registry(
            ledger_repo, AssetRepository(session), AssetProfileRepository(session), user_id
        )
    # Só CVM: nada sai do computador (a tela chama sozinha ao abrir); a B3 só no clique.
    fetched = IndustryFetch() if only_funds else industry.industries(companies)
    fund_fetch = registry.funds(funds) if funds else FundFetch()
    with transaction(factory) as session:
        LedgerRepository(session, None).lock_user(user_id)
        portfolio_id = resolve_portfolio(PortfolioRepository(session), user_id, header)
        repos = (
            LedgerRepository(session, portfolio_id),
            AssetRepository(session),
            AssetProfileRepository(session),
            AuditRepository(session),
        )
        return _Suggested(
            companies=cases.apply_industries(*repos, user_id, fetched),
            funds=cases.apply_funds(*repos, user_id, fund_fetch),
            funds_failed=sorted(fund_fetch.failed),
            fund_types=cases.apply_fii_types(*repos, user_id),
        )


@router.post("/assets/profiles/suggest")
def suggest_profiles(  # noqa: PLR0917 - sessão, provedores, trava e header injetados
    user_id: Annotated[uuid.UUID, Depends(logged_in_user_id)],
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    provider: Annotated[IndustryProvider, Depends(get_industry_provider)],
    registry: Annotated[FundRegistryProvider, Depends(get_fund_registry)],
    gate: Annotated[ReportGate, Depends(get_profile_suggest_gate)],
    x_carteira_portfolio: PortfolioHeader = None,
    sources: Literal["todas", "cvm"] = "todas",
) -> SuggestOut:
    """Setor e segmento das ações pela B3 (só o código de 4 letras sai) e gestora e
    administrador dos FIIs pelos dados abertos da CVM (nada sai) e tipo e segmento dos FIIs
    conhecidos pela lista fixa (nada sai), só no que está vazio.
    `sources=cvm` faz só a parte da CVM (a tela pode chamar sem a pessoa clicar)."""
    try:
        with gate.slot(user_id):
            result = _suggest(
                factory,
                (provider, registry),
                user_id,
                x_carteira_portfolio,
                only_funds=sources == "cvm",
            )
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "A busca na B3 já está rodando."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    return SuggestOut(
        filled=result.companies.filled,
        kept=result.companies.kept,
        failed=result.companies.failed,
        funds_filled=result.funds[0],
        funds_kept=result.funds[1],
        funds_failed=result.funds_failed,
        fund_types_filled=result.fund_types,
    )


# Troca de código (de-para), ADR 0013. Por pessoa: vale em todas as carteiras dela.


class AliasIn(BaseModel):
    old: str = Field(min_length=1, max_length=12)
    new: str = Field(min_length=1, max_length=12)


class AliasOut(BaseModel):
    old: str
    new: str


class AliasResultOut(AliasOut):
    rows: int  # negociações, eventos e proventos que mudaram de código
    twins: int  # negociações juntadas que parecem repetir outra (conferir)


def _alias_repos(db: DbSession) -> tuple[TickerAliasRepository, PortfolioRepository]:
    return TickerAliasRepository(db), PortfolioRepository(db)


AliasRepos = Annotated[tuple[TickerAliasRepository, PortfolioRepository], Depends(_alias_repos)]


@router.get("/assets/aliases")
def list_aliases(user_id: CurrentUserId, repos: AliasRepos) -> list[AliasOut]:
    return [AliasOut(old=a.old, new=a.new) for a in alias_cases.list_aliases(repos[0], user_id)]


@router.put("/assets/aliases")
def add_alias(
    body: AliasIn, user_id: CurrentUserId, repo: PersonLedger, repos: AliasRepos, audit_repo: Audit
) -> AliasResultOut:
    """Registra "o código antigo agora é o novo" e junta o histórico (1 para 1)."""
    try:
        result = alias_cases.add_alias(
            repo, repos[1], repos[0], audit_repo, user_id, body.old, body.new
        )
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return AliasResultOut(old=result.old, new=result.new, rows=result.rows, twins=result.twins)


@router.delete("/assets/aliases/{old}", status_code=status.HTTP_204_NO_CONTENT)
def remove_alias(
    old: str, user_id: CurrentUserId, repo: PersonLedger, repos: AliasRepos, audit_repo: Audit
) -> Response:
    """Desfaz a troca: as linhas que ela mudou voltam ao código antigo."""
    try:
        alias_cases.remove_alias(repo, repos[1], repos[0], audit_repo, user_id, old)
    except alias_cases.AliasNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
