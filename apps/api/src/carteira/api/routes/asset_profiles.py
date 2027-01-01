"""Cadastro dos ativos para a distribuição (plano 2026-11-28-asset-distribution).

- `GET /assets/profiles`: os ativos da carteira em uso e os acompanhados (`watched`) com
  classe, moeda, setor, segmento, gestora e região (efetiva e se é automática).
- `PUT /assets/{ticker}/profile` / `DELETE`: grava ou apaga o cadastro (404 se o ativo
  não está na carteira nem na lista de acompanhamento; 422 se o texto tem caractere de
  controle ou é longo demais).
- `PUT /assets/{ticker}/fee`: só a taxa de administração ao ano (nula apaga).
- `GET /assets/groups`, `PUT`/`DELETE /assets/groups/{ticker}`: códigos agrupados nos
  totais de proventos (ADR 0029), automáticos e à mão; da pessoa, em todas as carteiras.
- `POST /assets/profiles/suggest`: preenche o que está vazio (ADR 0012) pela lista fixa,
  pela CVM, pela B3 e pelo Yahoo. Três fases, sem conexão presa durante os terceiros; uma
  por pessoa (429).
Sempre do usuário da sessão, com o header anti-CSRF.
"""

import threading
import uuid
from dataclasses import dataclass
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi import Path as PathParam
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.market_data.b3_profile import B3ProfileProvider
from carteira.adapters.market_data.cvm_funds import CvmFundProvider
from carteira.adapters.market_data.yahoo_profile import YahooProfileProvider
from carteira.adapters.persistence.db import transaction
from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import (
    AssetGroupRepository,
    AssetProfileRepository,
    AssetRepository,
    AuditRepository,
    IncomeRepository,
    LedgerRepository,
    TickerAliasRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    DbSession,
    PortfolioHeader,
    asset_groups,
    asset_profiles,
    assets,
    audit,
    get_session_factory,
    income,
    ledger,
    logged_in_user_id,
    person_ledger,
    require_web_client,
    resolve_portfolio,
)
from carteira.api.formatting import plain
from carteira.api.report_gate import ReportBusyError, ReportGate, get_profile_suggest_gate
from carteira.application import asset_groups as group_cases
from carteira.application import asset_profiles as cases
from carteira.application import ticker_aliases as alias_cases
from carteira.application.allocation import AssetNotFoundError
from carteira.domain.errors import DomainError
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.profile import (
    MAX_ADMINISTRATOR,
    MAX_CATEGORY,
    MAX_LEGAL_NAME,
    MAX_MANAGER,
    MAX_SECTOR,
    MAX_SEGMENT,
    CompanyProvider,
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
Income = Annotated[IncomeRepository, Depends(income)]
Groups = Annotated[AssetGroupRepository, Depends(asset_groups)]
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
    cnpj: str | None = None  # 14 posições, sem pontuação
    legal_name: str | None = None
    notes: str | None = None  # anotação livre da tela do ativo
    annual_fee_pct: str | None = None  # taxa de administração ao ano, digitada
    category: str | None = None  # nome livre da pessoa; não muda imposto nem metas
    watched: bool = False  # da lista de acompanhamento, sem posição aberta nesta carteira


class NotesIn(BaseModel):
    notes: str | None = Field(default=None, max_length=cases.MAX_NOTES * 2)


class FeeIn(BaseModel):
    annual_fee_pct: Decimal | None = Field(ge=0, le=cases.MAX_ANNUAL_FEE, decimal_places=4)


class ProfileIn(BaseModel):
    # Limites folgados aqui; o domínio limpa (espaços) e aplica o limite exato.
    sector: str | None = Field(default=None, max_length=MAX_SECTOR * 2)
    segment: str | None = Field(default=None, max_length=MAX_SEGMENT * 2)
    manager: str | None = Field(default=None, max_length=MAX_MANAGER * 2)
    administrator: str | None = Field(default=None, max_length=MAX_ADMINISTRATOR * 2)
    region: RegionName | None = None  # nulo = automática
    cnpj: str | None = Field(default=None, max_length=40)
    legal_name: str | None = Field(default=None, max_length=MAX_LEGAL_NAME * 2)
    category: str | None = Field(default=None, max_length=MAX_CATEGORY * 2)

    def to_input(self, ticker: str) -> cases.ProfileInput:
        return cases.ProfileInput(
            ticker=ticker,
            sector=self.sector,
            segment=self.segment,
            manager=self.manager,
            administrator=self.administrator,
            region=Region(self.region) if self.region else None,
            cnpj=self.cnpj,
            legal_name=self.legal_name,
            category=self.category,
            # Tela antiga aberta, que não conhece o campo: a categoria salva fica.
            keep_category="category" not in self.model_fields_set,
        )


class ProfileItemIn(ProfileIn):
    ticker: str = Field(min_length=1, max_length=12)


class ProfilesIn(BaseModel):
    items: list[ProfileItemIn] = Field(max_length=cases.MAX_BATCH)


class SuggestOut(BaseModel):
    filled: int  # ações com setor, segmento, CNPJ ou razão social novos (B3)
    failed: list[str]  # ações, BDRs, stocks e REITs que ninguém respondeu
    companies_filled: int = 0  # ações, BDRs, stocks e REITs com setor novo (Yahoo)
    funds_filled: int = 0  # FIIs e ETFs com gestora, administrador, CNPJ ou razão social (CVM)
    funds_failed: list[str] = []
    known_filled: int = 0  # FIIs, ETFs e cripto com setor e segmento novos (lista fixa)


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
        cnpj=view.cnpj,
        legal_name=view.legal_name,
        notes=view.notes,
        annual_fee_pct=None if view.annual_fee_pct is None else plain(view.annual_fee_pct),
        category=view.category,
        watched=view.watched,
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
    # O ativo já vendido também (a tela do ativo): a lista só tem as posições abertas.
    return _out(cases.profile_of(repo, asset_repo, profile_repo, user_id, code))


@router.get("/assets/{ticker}/profile")
def get_profile(
    ticker: str, user_id: CurrentUserId, repo: Ledger, asset_repo: Assets, profile_repo: Profiles
) -> ProfileOut:
    """O cadastro de um ativo do histórico, aberto ou já vendido, ou só acompanhado."""
    try:
        return _out(cases.profile_of(repo, asset_repo, profile_repo, user_id, ticker))
    except AssetNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.put("/assets/{ticker}/notes")
def save_notes(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    ticker: str,
    body: NotesIn,
    user_id: CurrentUserId,
    repo: Ledger,
    asset_repo: Assets,
    profile_repo: Profiles,
    audit_repo: Audit,
) -> ProfileOut:
    """Só a anotação do ativo (vazia apaga); o resto do cadastro não muda."""
    try:
        code = cases.save_notes(repo, profile_repo, audit_repo, user_id, ticker, body.notes)
    except AssetNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return _out(cases.profile_of(repo, asset_repo, profile_repo, user_id, code))


@router.put("/assets/{ticker}/fee")
def save_fee(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    ticker: str,
    body: FeeIn,
    user_id: CurrentUserId,
    repo: Ledger,
    asset_repo: Assets,
    profile_repo: Profiles,
    audit_repo: Audit,
) -> ProfileOut:
    """Só a taxa de administração ao ano; o resto do cadastro não muda."""
    try:
        code = cases.save_fee(repo, profile_repo, audit_repo, user_id, ticker, body.annual_fee_pct)
    except AssetNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return _out(cases.profile_of(repo, asset_repo, profile_repo, user_id, code))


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


_COMPANIES: YahooProfileProvider | None = None


def get_company_provider() -> CompanyProvider:
    """Um por processo: cache de setor e segmento do Yahoo (dado público)."""
    global _COMPANIES  # noqa: PLW0603 - cliente HTTP, executor e cache reaproveitados
    with _PROVIDER_LOCK:
        if _COMPANIES is None:
            _COMPANIES = YahooProfileProvider()
        return _COMPANIES


def get_industry_provider() -> IndustryProvider:
    """Um por processo, criado na primeira busca (cache compartilhado; substituível)."""
    global _PROVIDER  # noqa: PLW0603 - cliente HTTP, executor e cache reaproveitados
    with _PROVIDER_LOCK:
        if _PROVIDER is None:
            _PROVIDER = B3ProfileProvider()
        return _PROVIDER


@dataclass(frozen=True, slots=True)
class _Suggested:
    stocks: int
    companies: int
    failed: list[str]
    funds: int
    funds_failed: list[str]
    known: int


def _suggest(
    factory: sessionmaker[Session],
    providers: tuple[IndustryProvider, FundRegistryProvider, CompanyProvider],
    user_id: uuid.UUID,
    header: str | None,
    *,
    only_local: bool,
) -> _Suggested:
    """Códigos numa transação curta, terceiros sem conexão aberta, gravação numa transação
    nova sob a trava da pessoa (carteira conferida de novo: apagada no meio dá 404)."""
    industry, registry, company = providers
    with transaction(factory) as session:
        portfolio_id = resolve_portfolio(PortfolioRepository(session), user_id, header)
        ledger_repo = LedgerRepository(session, portfolio_id)
        asset_repo, profile_repo = AssetRepository(session), AssetProfileRepository(session)
        funds = cases.funds_lacking_registry(ledger_repo, asset_repo, profile_repo, user_id)
        lacking = cases.companies_lacking_sector(ledger_repo, asset_repo, profile_repo, user_id)
        no_cnpj = cases.stocks_lacking_cnpj(ledger_repo, asset_repo, profile_repo, user_id)
    # Só a lista fixa e a CVM: nada sai do computador. A B3 antes do Yahoo, que fica com o
    # que ela não respondeu (BDRs, exterior e ação que falhou): o setor dela é o daqui.
    if only_local:
        lacking, no_cnpj = {}, set()
    stocks = {ticker[:4] for ticker, (found, _) in lacking.items() if found is AssetClass.ACOES} | {
        ticker[:4] for ticker in no_cnpj
    }
    fetched = industry.industries(stocks) if stocks else IndustryFetch()
    asked = {
        ticker: currency
        for ticker, (found, currency) in lacking.items()
        if found is not AssetClass.ACOES or ticker[:4] not in fetched.found
    }
    others = company.companies(asked) if asked else IndustryFetch()
    fund_fetch = registry.funds(set(funds.values())) if funds else FundFetch()
    fund_failed = set(fund_fetch.failed)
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
            known=cases.apply_known(*repos, user_id),
            stocks=cases.apply_industries(*repos, user_id, fetched),
            companies=cases.apply_companies(*repos, user_id, others),
            failed=others.failed,
            funds=cases.apply_funds(*repos, user_id, fund_fetch),
            funds_failed=sorted(t for t, code in funds.items() if code in fund_failed),
        )


@router.post("/assets/profiles/suggest")
def suggest_profiles(  # noqa: PLR0917 - sessão, provedores, trava e header injetados
    user_id: Annotated[uuid.UUID, Depends(logged_in_user_id)],
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    provider: Annotated[IndustryProvider, Depends(get_industry_provider)],
    registry: Annotated[FundRegistryProvider, Depends(get_fund_registry)],
    company: Annotated[CompanyProvider, Depends(get_company_provider)],
    gate: Annotated[ReportGate, Depends(get_profile_suggest_gate)],
    x_carteira_portfolio: PortfolioHeader = None,
    sources: Literal["todas", "cvm"] = "cvm",
) -> SuggestOut:
    """Preenche só o que está vazio: a lista fixa e a CVM (nada sai), a B3 (o código de 4
    letras das ações) e o Yahoo (o código de ações, BDRs, stocks e REITs sem setor).
    Sem `sources`, só a lista fixa e a CVM (`cvm`): B3 e Yahoo só com `sources=todas`, que a
    tela manda no clique ou, ao abrir, com as cotações ligadas."""
    try:
        with gate.slot(user_id):
            result = _suggest(
                factory,
                (provider, registry, company),
                user_id,
                x_carteira_portfolio,
                only_local=sources == "cvm",
            )
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS,
                "O preenchimento já está rodando. Tente em instantes.",
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    return SuggestOut(
        filled=result.stocks,
        failed=result.failed,
        companies_filled=result.companies,
        funds_filled=result.funds,
        funds_failed=result.funds_failed,
        known_filled=result.known,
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


# Códigos agrupados nos proventos (ADR 0029). Por pessoa: vale em todas as carteiras.


class GroupIn(BaseModel):
    # Igual ao código = deixar separado (desliga o agrupamento automático).
    parent: str = Field(min_length=1, max_length=12)


class GroupOut(BaseModel):
    ticker: str
    parent: str  # igual a `ticker` = separado
    automatic: bool


def _group_out(view: group_cases.GroupView) -> GroupOut:
    return GroupOut(ticker=view.ticker, parent=view.parent, automatic=view.automatic)


@router.get("/assets/groups")
def list_groups(
    user_id: CurrentUserId, repo: Ledger, income_repo: Income, group_repo: Groups
) -> list[GroupOut]:
    """Os agrupamentos que valem nos códigos da carteira em uso (automáticos e à mão) e os
    feitos à mão para códigos de outras carteiras."""
    codes = _codes(repo, income_repo, user_id)
    return [_group_out(view) for view in group_cases.list_groups(group_repo, user_id, codes)]


def _codes(repo: LedgerRepository, income_repo: IncomeRepository, user_id: uuid.UUID) -> set[str]:
    """Os códigos da carteira em uso: lançamentos, eventos e proventos."""
    codes = {entry.ticker for entry in repo.list_ledger(user_id)}
    return codes | {event.ticker for event in income_repo.list_events(user_id)}


@router.put("/assets/groups/{ticker}")
def set_group(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    ticker: Annotated[str, PathParam(min_length=1, max_length=12)],
    body: GroupIn,
    user_id: CurrentUserId,
    repo: Ledger,
    income_repo: Income,
    group_repo: Groups,
    audit_repo: Audit,
) -> GroupOut:
    """Agrupa o código com outro nos totais de proventos (ou o deixa separado)."""
    try:
        codes = _codes(repo, income_repo, user_id)
        view = group_cases.set_group(
            repo, group_repo, audit_repo, user_id, ticker, body.parent, codes
        )
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return _group_out(view)


@router.delete("/assets/groups/{ticker}", status_code=status.HTTP_204_NO_CONTENT)
def remove_group(
    ticker: Annotated[str, PathParam(min_length=1, max_length=12)],
    user_id: CurrentUserId,
    repo: PersonLedger,
    group_repo: Groups,
    audit_repo: Audit,
) -> Response:
    """Desfaz a escolha feita à mão: volta a valer o agrupamento automático."""
    try:
        group_cases.remove_group(repo, group_repo, audit_repo, user_id, ticker)
    except group_cases.GroupNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
