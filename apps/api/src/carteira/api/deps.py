"""Dependências compartilhadas: banco, configurações, usuário e carteira atuais, anti-CSRF."""

import ipaddress
import logging
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, date, datetime, timedelta, timezone
from functools import lru_cache
from typing import Annotated
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import Cookie, Depends, Header, HTTPException, Request, status
from sqlalchemy import URL
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.market_data.bcb import (
    BcbCdiProvider,
    BcbIpcaProvider,
    BcbPtaxBuyProvider,
    BcbPtaxProvider,
    BcbSelicProvider,
)
from carteira.adapters.market_data.crypto_mood import AlternativeMeProvider
from carteira.adapters.market_data.cvm_quotas import CvmQuotaProvider
from carteira.adapters.market_data.ibge import IbgePriceProvider
from carteira.adapters.market_data.tesouro_transparente import TesouroTransparenteProvider
from carteira.adapters.persistence.db import (
    PRICE_WRITER_MAX_OVERFLOW,
    PRICE_WRITER_POOL_SIZE,
    SESSION_WRITER_MAX_OVERFLOW,
    SESSION_WRITER_POOL_SIZE,
    SESSION_WRITER_TIMEOUT_SECONDS,
    make_engine,
    make_session_factory,
    runtime_database_url,
    transaction,
)
from carteira.adapters.persistence.notices import NoticeMarkRepository
from carteira.adapters.persistence.passkeys import PasskeyRepository
from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import (
    AllocationRepository,
    AssetGoalRepository,
    AssetGroupRepository,
    AssetProfileRepository,
    AssetRepository,
    AssetSettingsRepository,
    AuditRepository,
    BrokerageNoteRepository,
    ConcentrationRepository,
    ContributionPlanRepository,
    CorporateEventRepository,
    DollarConversionRepository,
    HoldingRepository,
    IncomeRepository,
    IndexRateRepository,
    InviteRepository,
    LedgerRepository,
    LendingRepository,
    PasswordResetRepository,
    PriceHistoryRepository,
    RebalanceRepository,
    ReserveRepository,
    SessionRepository,
    SubscriptionRightsRepository,
    TaxRepository,
    TickerAliasRepository,
    TwoFactorRepository,
    UserRepository,
    WatchlistRepository,
)
from carteira.adapters.persistence.shares import ShareRepository
from carteira.application.auth import OpenSession, open_session, touch
from carteira.application.imports import Repositories
from carteira.application.shares import Repositories as ShareCases
from carteira.core.config import Settings, get_settings
from carteira.core.devices import describe
from carteira.domain.benchmark import RateProvider, SelicProvider
from carteira.domain.finance.price_inflation import GroupPriceProvider
from carteira.domain.fixed_income import TreasuryPriceProvider
from carteira.domain.market import UsdBuyRateProvider, UsdRateProvider
from carteira.domain.market_mood import CryptoMoodProvider
from carteira.domain.portfolio.fund_quota import FundQuotaProvider

logger = logging.getLogger(__name__)

SESSION_COOKIE = "carteira_session"
WEB_CLIENT_HEADER_VALUE = "web"
# Carteira ativa (ADR 0009). Sem o header, vale a principal.
PORTFOLIO_HEADER = "X-Carteira-Portfolio"
PORTFOLIO_NOT_FOUND = "Carteira não encontrada."
# Código estável da resposta: só este 404 faz a web voltar para a principal.
PORTFOLIO_NOT_FOUND_CODE = "portfolio_not_found"


class SecondStepRequiredError(Exception):
    """Falta ligar a verificação em duas etapas: 403 com `two_factor_setup_required`."""


class AdminLockedError(Exception):
    """A Administração venceu (ou nunca foi liberada) nesta sessão: 403 com `admin_locked`."""


class PortfolioNotFoundError(Exception):
    """A carteira do header não é da pessoa (ou sumiu): 404 com `PORTFOLIO_NOT_FOUND_CODE`."""


@lru_cache(maxsize=1)
def get_session_factory() -> sessionmaker[Session]:
    """Uma engine por processo, criada sob demanda (substituída nos testes)."""
    return make_session_factory(make_engine(runtime_database_url(get_settings())))


def get_db(
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
) -> Iterator[Session]:
    """Uma transação por requisição: commit no sucesso, rollback em qualquer erro."""
    with transaction(factory) as session:
        yield session


# `scope="function"`: grava antes de a resposta sair. O padrão do FastAPI grava depois, e a tela
# que relê em seguida poderia ver o dado velho (ou um "salvo" que o banco recusou).
DbSession = Annotated[Session, Depends(get_db, scope="function")]


def app_settings(request: Request) -> Settings:
    settings: Settings = request.app.state.settings
    return settings


_LOOPBACK = frozenset({"127.0.0.1", "::1"})


def client_ip(request: Request) -> str:
    """IP de quem chamou, para o limite de tentativas.

    Usa o endereço da conexão: headers como X-Forwarded-For são forjáveis. Com
    `TRUST_CLOUDFLARE_IP=true` (Cloudflare Tunnel), vale o `CF-Connecting-IP`, mas só quando
    a conexão vem do loopback (o túnel na mesma máquina) e o valor é um IP de verdade.
    Com `TRUST_TAILSCALE_IP=true` (Tailscale Funnel), vale o `X-Forwarded-For`, que ele
    sobrescreve: a última parte que não é o próprio computador, porque um proxy no caminho
    só acrescenta à direita.
    """
    peer = request.client.host if request.client else "desconhecido"
    settings: Settings = request.app.state.settings
    if peer not in _LOOPBACK:
        return peer
    if settings.trust_cloudflare_ip:
        forwarded = request.headers.get("cf-connecting-ip", "").strip()
    elif settings.trust_tailscale_ip:
        parts = [p.strip() for p in request.headers.get("x-forwarded-for", "").split(",")]
        forwarded = next((p for p in reversed(parts) if p and p not in _LOOPBACK), "")
    else:
        return peer
    try:
        address = ipaddress.ip_address(forwarded)
    except ValueError:
        return peer
    if isinstance(address, ipaddress.IPv6Address):
        if address.ipv4_mapped is not None:
            return str(address.ipv4_mapped)
        # Quem tem um prefixo IPv6 troca de endereço a cada tentativa: conta o /64 inteiro.
        return str(ipaddress.ip_network(f"{address}/64", strict=False))
    return str(address)


def require_web_client(
    x_carteira_client: Annotated[str | None, Header()] = None,
    sec_fetch_site: Annotated[str | None, Header()] = None,
) -> None:
    """Anti-CSRF: header próprio (força preflight) e recusa de `Sec-Fetch-Site: cross-site`.

    Somado ao cookie SameSite=Lax, impede que outro site dispare ações em nome do usuário.
    """
    if x_carteira_client != WEB_CLIENT_HEADER_VALUE or sec_fetch_site == "cross-site":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Requisição não permitida.")


@lru_cache(maxsize=4)
def _session_writer(url: URL) -> sessionmaker[Session]:
    """Pool mínimo só para anotar o uso da sessão: o pedido já segura uma conexão do pool
    principal e não pode esperar por outra dele (DE-4)."""
    return make_session_factory(
        make_engine(
            url,
            pool_size=SESSION_WRITER_POOL_SIZE,
            max_overflow=SESSION_WRITER_MAX_OVERFLOW,
            pool_timeout=SESSION_WRITER_TIMEOUT_SECONDS,
        )
    )


def _touch_if_stale(
    factory: sessionmaker[Session], token: str, found: OpenSession, now: datetime
) -> None:
    """Anota o uso (no máximo uma vez por hora) numa transação própria e curta: na da rota,
    a linha ficaria presa até o fim de um pedido lento e "desconectar" esperaria por ele.

    Não conseguir anotar não nega o pedido: o próximo tenta de novo."""
    if not found.needs_touch(now):
        return
    try:
        with transaction(_session_writer(factory.kw["bind"].url)) as session:
            touch(SessionRepository(session), token, found, now)
    except SQLAlchemyError as exc:
        logger.warning("session touch failed: %s", type(exc).__name__)


# O que se alcança com a senha certa e sem a segunda etapa, quando ela é obrigatória: saber
# quem é e ligar a verificação. O resto é negado por padrão, inclusive rota nova.
_BEFORE_TWO_FACTOR = frozenset(
    {
        ("GET", "/auth/me"),
        ("GET", "/account/2fa"),
        ("POST", "/account/2fa/setup"),
        ("POST", "/account/2fa/enable"),
    }
)


# O aparelho busca o texto do aviso sozinho: isso não é a pessoa usando o app, e contar como
# uso manteria aberta uma sessão esquecida.
_NOT_A_USE = "/phone-notices/latest"


def _check_second_step(request: Request, db: Session, user_id: uuid.UUID) -> None:
    settings: Settings = request.app.state.settings
    if not settings.two_factor_required:
        return
    if (request.method, request.url.path) in _BEFORE_TWO_FACTOR:
        return
    row = TwoFactorRepository(db).get(user_id)
    if row is None or row.enabled_at is None:
        raise SecondStepRequiredError


def current_user_id(
    request: Request,
    db: DbSession,
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    carteira_session: Annotated[str | None, Cookie()] = None,
) -> uuid.UUID:
    """`user_id` sempre da sessão, nunca do corpo/URL (regra security.md)."""
    if carteira_session:
        now = datetime.now(UTC)
        found = open_session(SessionRepository(db), carteira_session, now)
        if found is not None:
            _check_second_step(request, db, found.user_id)
            if request.url.path != _NOT_A_USE:
                _touch_if_stale(factory, carteira_session, found, now)
            return found.user_id
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Faça login para continuar.")


CurrentUserId = Annotated[uuid.UUID, Depends(current_user_id)]


def logged_in_user_id(
    request: Request,
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
    carteira_session: Annotated[str | None, Cookie()] = None,
) -> uuid.UUID:
    """Como `current_user_id`, mas devolve a conexão antes da rota.

    Para rotas que não usam o banco e esperam um terceiro lento (indicadores do mercado) ou
    fazem trabalho longo antes de usá-lo (ler PDFs de notas, até 80 s): a conexão não fica
    presa e o Postgres não encerra a transação parada por mais de 1 min.
    """
    if carteira_session:
        now = datetime.now(UTC)
        with transaction(factory) as session:
            found = open_session(SessionRepository(session), carteira_session, now)
            if found is not None:
                _check_second_step(request, session, found.user_id)
        if found is not None:
            _touch_if_stale(factory, carteira_session, found, now)
            return found.user_id
    raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Faça login para continuar.")


def portfolios(db: DbSession) -> PortfolioRepository:
    return PortfolioRepository(db)


def current_portfolio(
    user_id: CurrentUserId,
    db: DbSession,
    x_carteira_portfolio: Annotated[str | None, Header(max_length=64)] = None,
) -> uuid.UUID:
    """Carteira ativa: a do header, se for da pessoa da sessão; sem header, a principal.

    O id vem do cliente, então só vale depois de conferido contra a sessão: formato
    inválido, carteira apagada ou de outra pessoa dão o mesmo 404 (não revela que existe).
    """
    return resolve_portfolio(PortfolioRepository(db), user_id, x_carteira_portfolio)


def resolve_portfolio(
    repo: PortfolioRepository, user_id: uuid.UUID, header: str | None
) -> uuid.UUID:
    """A conferência de `current_portfolio`, para rotas que abrem a própria transação."""
    if header is None:
        return repo.main(user_id).id
    try:
        wanted = uuid.UUID(header)
    except ValueError:
        raise PortfolioNotFoundError from None
    if repo.get(user_id, wanted) is None:
        raise PortfolioNotFoundError
    return wanted


PortfolioHeader = Annotated[str | None, Header(alias=PORTFOLIO_HEADER, max_length=64)]
SessionFactory = Annotated[sessionmaker[Session], Depends(get_session_factory)]
LoggedInUserId = Annotated[uuid.UUID, Depends(logged_in_user_id)]


def checked_portfolio(
    factory: SessionFactory, user_id: LoggedInUserId, x_carteira_portfolio: PortfolioHeader = None
) -> uuid.UUID:
    """A carteira do header conferida numa transação que já termina. Para rotas que passam
    muito tempo sem o banco (ler PDFs): carteira errada dá 404 antes do trabalho todo."""
    with transaction(factory) as session:
        return resolve_portfolio(PortfolioRepository(session), user_id, x_carteira_portfolio)


@contextmanager
def portfolio_transaction(
    factory: sessionmaker[Session], user_id: uuid.UUID, header: str | None, *, lock: bool = False
) -> Iterator[tuple[Session, uuid.UUID]]:
    """Uma transação nova, aberta só depois do trabalho longo, com a carteira conferida de
    novo (apagada no meio dá 404). Uma transação parada por mais de 1 min é encerrada pelo
    Postgres (`idle_in_transaction_session_timeout`), e ler 100 PDFs pode levar 80 s.
    Com `lock` (gravação), a trava da pessoa vem antes da conferência: apagar a carteira no
    meio espera a gravação ou faz a conferência dar 404."""
    with transaction(factory) as session:
        if lock:
            LedgerRepository(session, None).lock_user(user_id)
        yield session, resolve_portfolio(PortfolioRepository(session), user_id, header)


CurrentPortfolio = Annotated[uuid.UUID, Depends(current_portfolio)]


def main_portfolio(user_id: CurrentUserId, db: DbSession) -> uuid.UUID:
    """A principal, qualquer que seja a carteira ativa: imposto e reserva usam só ela."""
    return PortfolioRepository(db).main(user_id).id


MainPortfolio = Annotated[uuid.UUID, Depends(main_portfolio)]


def users(db: DbSession) -> UserRepository:
    return UserRepository(db)


def password_resets(db: DbSession) -> PasswordResetRepository:
    return PasswordResetRepository(db)


def invites(db: DbSession) -> InviteRepository:
    return InviteRepository(db)


def sessions(db: DbSession, request: Request) -> SessionRepository:
    return SessionRepository(db, device=describe(request.headers.get("user-agent")))


def passkeys(db: DbSession) -> PasskeyRepository:
    return PasskeyRepository(db)


def two_factor(db: DbSession) -> TwoFactorRepository:
    return TwoFactorRepository(db)


def ledger(db: DbSession, portfolio_id: CurrentPortfolio) -> LedgerRepository:
    return LedgerRepository(db, portfolio_id)


def brokerage_notes(db: DbSession, portfolio_id: CurrentPortfolio) -> BrokerageNoteRepository:
    return BrokerageNoteRepository(db, portfolio_id)


def lending(db: DbSession, portfolio_id: CurrentPortfolio) -> LendingRepository:
    return LendingRepository(db, portfolio_id)


def assets(db: DbSession) -> AssetRepository:
    return AssetRepository(db)


def asset_profiles(db: DbSession) -> AssetProfileRepository:
    return AssetProfileRepository(db)


def asset_groups(db: DbSession) -> AssetGroupRepository:
    """Códigos agrupados à mão (ADR 0029): da pessoa, valem em todas as carteiras."""
    return AssetGroupRepository(db)


def allocation(db: DbSession, portfolio_id: CurrentPortfolio) -> AllocationRepository:
    return AllocationRepository(db, portfolio_id)


def asset_settings(db: DbSession, portfolio_id: CurrentPortfolio) -> AssetSettingsRepository:
    return AssetSettingsRepository(db, portfolio_id)


def asset_goals(db: DbSession, portfolio_id: CurrentPortfolio) -> AssetGoalRepository:
    return AssetGoalRepository(db, portfolio_id)


def income(db: DbSession, portfolio_id: CurrentPortfolio) -> IncomeRepository:
    return IncomeRepository(db, portfolio_id)


def audit(db: DbSession) -> AuditRepository:
    return AuditRepository(db)


def events(db: DbSession, portfolio_id: CurrentPortfolio) -> CorporateEventRepository:
    return CorporateEventRepository(db, portfolio_id)


def subscription_rights(
    db: DbSession, portfolio_id: CurrentPortfolio
) -> SubscriptionRightsRepository:
    return SubscriptionRightsRepository(db, portfolio_id)


def holdings(db: DbSession, portfolio_id: CurrentPortfolio) -> HoldingRepository:
    return HoldingRepository(db, portfolio_id)


def person_ledger(db: DbSession) -> LedgerRepository:
    """A pessoa inteira, sem carteira (só para ler e travar): rotas de dado por pessoa
    (lista de acompanhamento, exclusão da conta) não dependem do header da carteira."""
    return LedgerRepository(db, None)


def main_ledger(db: DbSession, portfolio_id: MainPortfolio) -> LedgerRepository:
    return LedgerRepository(db, portfolio_id)


def contribution_plans(db: DbSession, portfolio_id: CurrentPortfolio) -> ContributionPlanRepository:
    return ContributionPlanRepository(db, portfolio_id)


def dollar_conversions(db: DbSession, portfolio_id: CurrentPortfolio) -> DollarConversionRepository:
    return DollarConversionRepository(db, portfolio_id)


def main_income(db: DbSession, portfolio_id: MainPortfolio) -> IncomeRepository:
    return IncomeRepository(db, portfolio_id)


def main_holdings(db: DbSession, portfolio_id: MainPortfolio) -> HoldingRepository:
    return HoldingRepository(db, portfolio_id)


def main_lending(db: DbSession, portfolio_id: MainPortfolio) -> LendingRepository:
    """Notas de aluguel da carteira principal (a declaração é dela, ADR 0009)."""
    return LendingRepository(db, portfolio_id)


def share_repositories(db: DbSession) -> ShareCases:
    """Visão da família: a pessoa inteira, sem carteira ativa (o acesso diz qual é)."""
    return ShareCases(
        shares=ShareRepository(db),
        portfolios=PortfolioRepository(db),
        users=UserRepository(db),
        audit=AuditRepository(db),
    )


def concentration(db: DbSession) -> ConcentrationRepository:
    return ConcentrationRepository(db)


def rebalance(db: DbSession) -> RebalanceRepository:
    return RebalanceRepository(db)


def reserve(db: DbSession) -> ReserveRepository:
    return ReserveRepository(db)


def index_rates(db: DbSession) -> IndexRateRepository:
    return IndexRateRepository(db)


@lru_cache(maxsize=4)
def _price_writer(url: URL) -> sessionmaker[Session]:
    """Um pool pequeno por banco só para gravar o cache de cotações (DE-4). Sai do
    mesmo endereço da fábrica em uso, então os testes continuam no banco de teste."""
    return make_session_factory(
        make_engine(url, pool_size=PRICE_WRITER_POOL_SIZE, max_overflow=PRICE_WRITER_MAX_OVERFLOW)
    )


def price_cache_writer(
    factory: Annotated[sessionmaker[Session], Depends(get_session_factory)],
) -> sessionmaker[Session]:
    bind = factory.kw["bind"]
    return _price_writer(bind.url)


def price_history(
    db: DbSession, writer: Annotated[sessionmaker[Session], Depends(price_cache_writer)]
) -> PriceHistoryRepository:
    return PriceHistoryRepository(db, writer=writer)


def notice_marks(db: DbSession) -> NoticeMarkRepository:
    return NoticeMarkRepository(db)


def watchlist(db: DbSession) -> WatchlistRepository:
    return WatchlistRepository(db)


def tax(db: DbSession) -> TaxRepository:
    return TaxRepository(db)


@lru_cache(maxsize=1)
def _bcb_cdi() -> BcbCdiProvider:
    """Um por processo, para aproveitar o intervalo entre novas buscas."""
    return BcbCdiProvider()


def get_rate_provider(request: Request) -> RateProvider | None:
    """CDI do Banco Central; `None` com BENCHMARKS_ENABLED=false (nada sai do servidor)."""
    settings: Settings = request.app.state.settings
    return _bcb_cdi() if settings.benchmarks_enabled else None


@lru_cache(maxsize=1)
def _bcb_selic() -> BcbSelicProvider:
    return BcbSelicProvider()


def get_selic_provider(request: Request) -> SelicProvider | None:
    """Selic do Banco Central; `None` com BENCHMARKS_ENABLED=false."""
    settings: Settings = request.app.state.settings
    return _bcb_selic() if settings.benchmarks_enabled else None


@lru_cache(maxsize=1)
def _bcb_ipca() -> BcbIpcaProvider:
    """Um por processo: o cache em memória do IPCA vale para todos (ADR 0015)."""
    return BcbIpcaProvider()


def get_inflation_provider(request: Request) -> BcbIpcaProvider | None:
    """IPCA do Banco Central; `None` com BENCHMARKS_ENABLED=false."""
    settings: Settings = request.app.state.settings
    return _bcb_ipca() if settings.benchmarks_enabled else None


@lru_cache(maxsize=1)
def _ibge_prices() -> IbgePriceProvider:
    """Um por processo: a resposta do dia vale para todos (ADR 0061)."""
    return IbgePriceProvider()


def get_price_group_provider(request: Request) -> GroupPriceProvider | None:
    """IPCA por grupo do IBGE; `None` com BENCHMARKS_ENABLED=false."""
    settings: Settings = request.app.state.settings
    return _ibge_prices() if settings.benchmarks_enabled else None


@lru_cache(maxsize=1)
def _crypto_mood() -> AlternativeMeProvider:
    """Um por processo: a resposta vale para todos (ADR 0064)."""
    return AlternativeMeProvider()


def get_crypto_mood_provider(request: Request) -> CryptoMoodProvider | None:
    """Medo e ganância em cripto; `None` com BENCHMARKS_ENABLED=false."""
    settings: Settings = request.app.state.settings
    return _crypto_mood() if settings.benchmarks_enabled else None


@lru_cache(maxsize=1)
def _bcb_ptax() -> BcbPtaxProvider:
    """Um por processo: o cache em memória da PTAX vale para todos (ADR 0016)."""
    return BcbPtaxProvider()


def ptax_provider(settings: Settings) -> UsdRateProvider | None:
    """PTAX do Banco Central; `None` com BENCHMARKS_ENABLED=false."""
    return _bcb_ptax() if settings.benchmarks_enabled else None


def get_ptax_provider(request: Request) -> UsdRateProvider | None:
    return ptax_provider(request.app.state.settings)


@lru_cache(maxsize=1)
def _bcb_ptax_buy() -> BcbPtaxBuyProvider:
    return BcbPtaxBuyProvider()


def get_ptax_buy_provider(request: Request) -> UsdBuyRateProvider | None:
    """PTAX de compra do Banco Central; `None` com BENCHMARKS_ENABLED=false."""
    settings: Settings = request.app.state.settings
    return _bcb_ptax_buy() if settings.benchmarks_enabled else None


@lru_cache(maxsize=1)
def _tesouro() -> TesouroTransparenteProvider:
    """Um por processo: o arquivo público vale o dia para todos (ADR 0020)."""
    return TesouroTransparenteProvider()


def get_treasury_provider() -> TreasuryPriceProvider:
    """Preços do Tesouro Transparente; as rotas só chamam com o opt-in de cotações."""
    return _tesouro()


@lru_cache(maxsize=1)
def _cvm_quotas() -> CvmQuotaProvider:
    """Um por processo: o arquivo público vale o dia para todos."""
    return CvmQuotaProvider()


def get_fund_quota_provider() -> FundQuotaProvider:
    """Cotas dos fundos na CVM; as rotas só chamam com o opt-in de cotações."""
    return _cvm_quotas()


def import_repositories(db: DbSession, portfolio_id: CurrentPortfolio) -> Repositories:
    """Repositórios que uma importação toca: mesma sessão (transação) e mesma carteira."""
    return Repositories(
        ledger=LedgerRepository(db, portfolio_id),
        income=IncomeRepository(db, portfolio_id),
        events=CorporateEventRepository(db, portfolio_id),
        holdings=HoldingRepository(db, portfolio_id),
        audit=AuditRepository(db),
        aliases=TickerAliasRepository(db),
        rights=SubscriptionRightsRepository(db, portfolio_id),
    )


# Brasil sem horário de verão desde 2019: usado só se o sistema não tiver a base de fusos.
_BRAZIL_FALLBACK = timezone(timedelta(hours=-3))


def local_now(settings: Settings) -> datetime:
    """Agora no fuso do app (America/Sao_Paulo por padrão)."""
    try:
        zone: ZoneInfo | timezone = ZoneInfo(settings.app_timezone)
    except ZoneInfoNotFoundError:
        zone = _BRAZIL_FALLBACK
    return datetime.now(UTC).astimezone(zone)


def today(request: Request) -> date:
    """Data de hoje no fuso do app; substituível nos testes."""
    return local_now(app_settings(request)).date()


Today = Annotated[date, Depends(today)]
