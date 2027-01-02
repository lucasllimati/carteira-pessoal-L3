"""Ponto de entrada da API."""

import logging
from collections.abc import Awaitable, Callable, Mapping

from fastapi import FastAPI, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from psycopg.errors import QueryCanceled
from sqlalchemy.exc import DataError, IntegrityError, OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from carteira import __version__
from carteira.adapters.connectors.sinacor.pdf import PdfPasswordError
from carteira.api import maintenance, note_upload
from carteira.api.deps import (
    PORTFOLIO_NOT_FOUND,
    PORTFOLIO_NOT_FOUND_CODE,
    SESSION_COOKIE,
    WEB_CLIENT_HEADER_VALUE,
    AdminLockedError,
    PortfolioNotFoundError,
    SecondStepRequiredError,
    client_ip,
)
from carteira.api.middleware import (
    BodySizeLimitMiddleware,
    HostCookieMiddleware,
    TelemetryMiddleware,
)
from carteira.api.rate_limit import MUTATING_METHODS, MutationLimiter
from carteira.api.routes import (
    account,
    administration,
    allocation,
    asset_history,
    asset_profiles,
    auth,
    brokerage_notes,
    contribution_plan,
    corporate_events,
    crypto_mood,
    custom_classes,
    dollar_account,
    dollar_cost,
    family,
    family_report,
    fgts,
    finance,
    finance_attachments,
    finance_bank,
    finance_broker,
    finance_closing,
    finance_duplicates,
    finance_entries,
    finance_foreign_tax,
    finance_funding,
    finance_insights,
    finance_investments,
    finance_irpf_folder,
    finance_learning,
    finance_links,
    finance_loans,
    finance_payables,
    finance_people,
    finance_planning,
    finance_prices,
    finance_receivables,
    finance_reconciliation,
    finance_recurring,
    finance_reminders,
    finance_rewards,
    finance_tag_limits,
    finance_warranties,
    goals,
    holdings,
    income,
    ledger,
    lending,
    magic_number,
    market,
    net_worth,
    notices,
    objectives,
    passkeys,
    pension,
    phone_notices,
    portfolio,
    portfolio_sheet,
    portfolios,
    price_alerts,
    price_ranges,
    purchase_reasons,
    reserve,
    returns,
    shares,
    side_by_side,
    simulator_scenarios,
    snapshot,
    subscription_rights,
    tax,
    tax_foreign,
    trades,
    trash,
    treasury,
    two_factor,
    unsold,
    watchlist,
)
from carteira.api.throttle import LoginThrottle
from carteira.application.portfolio_preview import PortfolioSheetFileError
from carteira.core.config import Settings, get_settings
from carteira.core.logging import configure_logging

logger = logging.getLogger(__name__)


def _portfolio_not_found() -> JSONResponse:
    return JSONResponse(
        status_code=404,
        content={"detail": PORTFOLIO_NOT_FOUND, "code": PORTFOLIO_NOT_FOUND_CODE},
    )


def _signed_in_web(headers: Mapping[bytes, bytes]) -> bool:
    """Tem cookie de sessão e o cabeçalho do cliente web (a sessão é conferida depois)."""
    cookie = headers.get(b"cookie", b"")
    client = headers.get(b"x-carteira-client")
    return f"{SESSION_COOKIE}=".encode() in cookie and client == WEB_CLIENT_HEADER_VALUE.encode()


def _limit_bodies(app: FastAPI) -> None:
    """Corta corpos grandes antes do parse do multipart (margem para os cabeçalhos)."""
    envelope = 64 * 1024  # os outros campos e as bordas do multipart
    batch = note_upload.MAX_BATCH_BYTES + envelope
    app.add_middleware(
        BodySizeLimitMiddleware,
        max_bytes=portfolio.MAX_UPLOAD_BYTES + envelope,
        larger={
            lending.router.prefix: batch,
            # gravar leva, além dos arquivos, as escolhas
            brokerage_notes.router.prefix: batch + brokerage_notes.MAX_CHOICES_TEXT,
            f"{brokerage_notes.router.prefix}/preview": batch,
        },
        may_grow=_signed_in_web,
    )


def _add_limiters(app: FastAPI) -> None:
    """Os limitadores em memória, um de cada por processo."""
    app.state.login_throttle = LoginThrottle()
    # Separada do login: um flood de logins não descarta o contador de senha de /account.
    app.state.reauth_throttle = LoginThrottle()
    # Dar acesso à carteira: conta todo pedido e não zera quando dá certo.
    app.state.share_throttle = LoginThrottle()
    app.state.mutation_limiter = MutationLimiter()


def _private_responses(app: FastAPI) -> None:
    """Dado financeiro nunca fica em cache (navegador, proxy ou túnel) nem é reinterpretado."""

    @app.middleware("http")
    async def private_responses(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response


def _add_outer_middlewares(app: FastAPI, settings: Settings) -> None:
    """Adicionados por último, envolvem tudo: o 413 e o 429 também saem sem cache."""
    _limit_bodies(app)
    _private_responses(app)
    app.add_middleware(TelemetryMiddleware)
    if settings.is_protected_env:
        # O último é o primeiro a ver o pedido: os limitadores já leem o nome curto.
        app.add_middleware(HostCookieMiddleware)


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings if settings is not None else get_settings()
    configure_logging(settings.app_log_level, file=settings.app_log_file)

    # Documentação interativa só fora de ambientes com dados reais.
    docs_enabled = not settings.is_protected_env
    app = FastAPI(
        title="Carteira Pessoal API",
        version=__version__,
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
        lifespan=maintenance.lifespan_for(
            settings.auth_cleanup_interval_minutes,
            audit_days=settings.audit_retention_days,
            settings=settings,
        ),
    )

    app.state.settings = settings
    _add_limiters(app)

    @app.middleware("http")
    async def limit_mutations(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Alterações por IP e por sessão por minuto; importação tem limite próprio."""
        if request.method in MUTATING_METHODS:
            limiter: MutationLimiter = request.app.state.mutation_limiter
            # O IP real de quem chamou: atrás do túnel, todos chegam pelo loopback e
            # dividiriam o mesmo balde (e o login, que passa por aqui, daria 429 para todos).
            ip = client_ip(request)
            # Trocas de código recalculam a pessoa inteira: custo de importação.
            heavy = request.url.path.startswith(
                (
                    "/imports",
                    "/trades/sheet",
                    "/portfolio/preview",
                    "/assets/aliases",
                    "/finance/imports",
                    "/finance/rules",
                    "/finance/transfers",
                    "/finance/bank",
                )
            ) or request.url.path.endswith("/attachments")  # envio de comprovante
            if not limiter.allow(request.cookies.get(SESSION_COOKIE), ip, is_import=heavy):
                return JSONResponse(
                    status_code=429,
                    content={
                        "detail": "Muitas alterações seguidas. Aguarde um minuto e tente de novo."
                    },
                )
        return await call_next(request)

    @app.exception_handler(OperationalError)
    def database_unavailable(request: Request, exc: OperationalError) -> JSONResponse:
        request.state.failure = type(exc.orig).__name__
        if isinstance(exc.orig, QueryCanceled):
            # Passou do statement_timeout (15 s), inclusive esperando outra importação.
            logger.warning("query canceled by statement_timeout")
            return JSONResponse(
                status_code=503,
                content={
                    "detail": "A operação demorou demais e foi interrompida. "
                    "Aguarde alguns segundos e tente de novo."
                },
            )
        # Banco parado, senha errada ou rede: resposta clara, sem detalhes internos.
        return JSONResponse(
            status_code=503,
            content={
                "detail": "Banco de dados indisponível no momento. "
                "Verifique se o PostgreSQL está rodando e tente de novo."
            },
        )

    @app.exception_handler(PoolTimeoutError)
    def no_free_connection(request: Request, exc: PoolTimeoutError) -> JSONResponse:
        request.state.failure = type(exc).__name__
        logger.warning("no free database connection")
        return JSONResponse(
            status_code=503,
            content={
                "detail": "Muitos pedidos ao mesmo tempo. Aguarde alguns segundos e tente de novo."
            },
        )

    @app.exception_handler(RequestValidationError)
    def invalid_request(_request: Request, exc: RequestValidationError) -> JSONResponse:
        # O handler padrão devolve também o valor recebido (`input`): um NaN ou 1e400 não
        # volta para JSON e virava 500, e o que a pessoa digitou (até senha) ia na resposta.
        errors = [{key: error[key] for key in ("type", "loc", "msg")} for error in exc.errors()]
        return JSONResponse(status_code=422, content={"detail": errors})

    @app.exception_handler(PdfPasswordError)
    def pdf_password(_request: Request, exc: PdfPasswordError) -> JSONResponse:
        # A tela usa o `code` para pedir ou corrigir a senha do PDF.
        return JSONResponse(status_code=422, content={"detail": str(exc), "code": exc.code})

    @app.exception_handler(PortfolioSheetFileError)
    def portfolio_sheet_file(_request: Request, exc: PortfolioSheetFileError) -> JSONResponse:
        # A tela usa o `code` para abrir a conferência do antes e depois.
        return JSONResponse(status_code=409, content={"detail": str(exc), "code": exc.code})

    @app.exception_handler(PortfolioNotFoundError)
    def portfolio_not_found(_request: Request, _exc: PortfolioNotFoundError) -> JSONResponse:
        return _portfolio_not_found()

    @app.exception_handler(SecondStepRequiredError)
    def second_step_required(_request: Request, _exc: SecondStepRequiredError) -> JSONResponse:
        # A tela usa o `code` para abrir o passo a passo da verificação.
        return JSONResponse(
            status_code=403,
            content={
                "detail": "Ligue a verificação em duas etapas para abrir a sua carteira.",
                "code": "two_factor_setup_required",
            },
        )

    @app.exception_handler(AdminLockedError)
    def admin_locked(_request: Request, _exc: AdminLockedError) -> JSONResponse:
        # A tela usa o `code` para pedir a senha e o código de novo.
        return JSONResponse(
            status_code=403,
            content={
                "detail": "Confirme a senha e o código para continuar.",
                "code": "admin_locked",
            },
        )

    @app.exception_handler(IntegrityError)
    @app.exception_handler(DataError)
    def database_conflict(_request: Request, exc: IntegrityError | DataError) -> JSONResponse:
        # O DETAIL do PostgreSQL ("Failing row contains ...") traria valores do usuário:
        # no log só o nome da constraint, ao cliente uma mensagem genérica.
        constraint = getattr(getattr(exc.orig, "diag", None), "constraint_name", None)
        logger.warning("database constraint rejected a change constraint=%s", constraint)
        if isinstance(constraint, str) and constraint.endswith("__portfolios"):
            # A carteira foi apagada entre a conferência do header e a gravação (outra
            # aba): a FK composta recusou; para a web, é a mesma carteira inexistente.
            return _portfolio_not_found()
        return JSONResponse(
            status_code=409,
            content={
                "detail": "Não foi possível salvar: os dados entram em conflito. Tente de novo."
            },
        )

    @app.get("/health", tags=["infra"])
    def health() -> dict[str, str]:
        return {"status": "ok", "version": __version__}

    # A ordem importa: `/assets/aliases` e `/assets/profiles` antes de `/assets/{ticker}`.
    for module in (
        auth,
        account,
        ledger,
        price_alerts,
        price_ranges,
        magic_number,
        contribution_plan,
        dollar_account,
        brokerage_notes,
        lending,
        returns,
        snapshot,
        trades,
        crypto_mood,
        treasury,
        portfolio_sheet,
        income,
        asset_profiles,
        asset_history,
        custom_classes,
        allocation,
        holdings,
        reserve,
        goals,
        net_worth,
        purchase_reasons,
        phone_notices,
        objectives,
        simulator_scenarios,
        corporate_events,
        subscription_rights,
        unsold,
        dollar_cost,
        notices,
        watchlist,
        market,
        tax,
        tax_foreign,
        pension,
        fgts,
        trash,
        two_factor,
        portfolios,
        shares,
        side_by_side,
        family,
        family_report,
        finance,
        finance_attachments,
        finance_bank,
        finance_closing,
        finance_entries,
        finance_insights,
        finance_learning,
        finance_links,
        finance_loans,
        finance_planning,
        finance_prices,
        finance_reconciliation,
        finance_funding,
        finance_duplicates,
        finance_foreign_tax,
        finance_broker,
        finance_investments,
        finance_irpf_folder,
        finance_people,
        finance_payables,
        finance_receivables,
        finance_recurring,
        finance_reminders,
        finance_tag_limits,
        finance_warranties,
        finance_rewards,
        administration,
    ):
        app.include_router(module.router)
    # Passkeys: um router na conta e outro no login (ADR 0022).
    app.include_router(passkeys.account_router)
    app.include_router(passkeys.auth_router)

    # Prévia de carteira sem login: só em local/test.
    if not settings.is_protected_env:
        app.include_router(portfolio.router)

    _add_outer_middlewares(app, settings)

    return app


app = create_app()
