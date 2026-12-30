"""Carteira salva: importar arquivos, listar/desfazer importações, carteira e evolução."""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    Header,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import (
    AllocationRepository,
    AssetGroupRepository,
    AssetRepository,
    AssetSettingsRepository,
    HoldingRepository,
    IncomeRepository,
    IndexRateRepository,
    LedgerRepository,
    PriceHistoryRepository,
)
from carteira.api.class_filter import chosen_class
from carteira.api.custom_class_out import CustomClassRef, custom_ref
from carteira.api.deps import (
    CurrentUserId,
    Today,
    allocation,
    asset_groups,
    asset_settings,
    assets,
    get_inflation_provider,
    get_rate_provider,
    holdings,
    import_repositories,
    index_rates,
    ledger,
    price_history,
    require_web_client,
)
from carteira.api.deps import income as income_repository
from carteira.api.formatting import cents, money_out, pct_out, plain
from carteira.api.report_gate import (
    ReportBusyError,
    ReportGate,
    get_contributions_gate,
    get_issues_gate,
    get_monthly_gains_gate,
    get_series_gate,
)
from carteira.api.routes.holdings import ClassName
from carteira.api.routes.portfolio import (
    MAX_UPLOAD_BYTES,
    LineErrorOut,
    PreviewOut,
    build_portfolio_response,
    get_history_provider,
    get_quote_provider,
)
from carteira.application import history, imports
from carteira.application import position_issues as issues_cases
from carteira.application import value_history as value_history_cases
from carteira.application.allocation import load_classes, load_targets
from carteira.application.asset_groups import income_groups
from carteira.application.asset_settings import ceilings, load_settings, ticker_targets
from carteira.application.fixed_income import InflationProvider
from carteira.application.holdings import list_holdings
from carteira.application.portfolio_preview import UnsupportedFileTypeError
from carteira.application.position_metrics import MetricsInput, months_held
from carteira.application.returns import cdi_and_ipca
from carteira.domain.benchmark import RateProvider
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError
from carteira.domain.ledger import normalize_ticker
from carteira.domain.market import PriceHistoryProvider, QuoteProvider
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.issues import CONFIRMABLE, fingerprint

router = APIRouter(tags=["carteira"])
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Assets = Annotated[AssetRepository, Depends(assets)]
Allocation = Annotated[AllocationRepository, Depends(allocation)]
Holdings = Annotated[HoldingRepository, Depends(holdings)]
ImportRepos = Annotated[imports.Repositories, Depends(import_repositories)]


class PortfolioExtras:
    """Proventos e preferências por ativo usados nos números novos da carteira."""

    def __init__(
        self,
        income: Annotated[IncomeRepository, Depends(income_repository)],
        settings: Annotated[AssetSettingsRepository, Depends(asset_settings)],
        groups: Annotated[AssetGroupRepository, Depends(asset_groups)],
    ) -> None:
        self.income = income
        self.settings = settings
        self.groups = groups


class Indexes:
    """CDI e IPCA do Banco Central (ADR 0005), para o ganho acima deles."""

    def __init__(
        self,
        rates: Annotated[IndexRateRepository, Depends(index_rates)],
        cdi: Annotated[RateProvider | None, Depends(get_rate_provider)],
        ipca: Annotated[InflationProvider | None, Depends(get_inflation_provider)],
    ) -> None:
        self._sources = (rates, cdi, ipca)

    def load(
        self, currency: Currency, today: date
    ) -> tuple[dict[date, Decimal], dict[YearMonth, Decimal]]:
        return cdi_and_ipca(*self._sources, currency, today)


class ImportCountOut(BaseModel):
    kind: str
    read: int
    inserted: int


class SkippedOut(BaseModel):
    label: str
    count: int


class ImportOut(BaseModel):
    import_id: uuid.UUID
    source: str
    kind: str
    file_name: str
    trades_read: int
    inserted: int
    duplicates: int
    already_imported: bool
    errors: list[LineErrorOut]
    # Lançamentos do extrato que não fecharam com a carteira salva (linha e motivo).
    rejected: list[LineErrorOut] = []
    breakdown: list[ImportCountOut] = []
    skipped: list[SkippedOut] = []
    notes: list[str] = []
    # Linhas deste arquivo que a pessoa excluiu e seguem de fora (`restore_excluded` as traz).
    excluded: int = 0
    # Importou só a partir de `since`; `older` linhas do arquivo são de antes e ficaram de fora.
    since: date | None = None
    older: int = 0


class ImportSummaryOut(BaseModel):
    id: uuid.UUID
    source: str
    file_name: str
    trades_read: int
    trades_inserted: int
    created_at: datetime


class MonthFlowOut(BaseModel):
    month: str
    currency: str
    bought: str
    sold: str
    invested: str


def _unprocessable(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


@router.post(
    "/imports", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_web_client)]
)
def create_import(
    *,
    user_id: CurrentUserId,
    repos: ImportRepos,
    file: Annotated[UploadFile, File()],
    restore_excluded: Annotated[bool, Form()] = False,
    since: Annotated[date | None, Form()] = None,
) -> ImportOut:
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Arquivo maior que 2 MB.")
    try:
        result = imports.import_file(
            repos,
            user_id,
            file_name=file.filename or "",
            content=content,
            restore_excluded=restore_excluded,
            since=since,
        )
    except UnsupportedFileTypeError as exc:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from None
    except DomainError as exc:
        raise _unprocessable(str(exc)) from None
    except ArithmeticError:
        raise _unprocessable("Valores do arquivo fora do intervalo aceito.") from None
    return ImportOut(
        import_id=result.import_id,
        source=result.source,
        kind=result.kind,
        file_name=result.file_name,
        trades_read=result.trades_read,
        inserted=result.inserted,
        duplicates=result.duplicates,
        already_imported=result.already_imported,
        errors=[LineErrorOut(line=e.line, message=e.message) for e in result.errors],
        rejected=[LineErrorOut(line=e.line, message=e.message) for e in result.rejected],
        breakdown=[
            ImportCountOut(kind=c.kind, read=c.read, inserted=c.inserted) for c in result.breakdown
        ],
        skipped=[SkippedOut(label=label, count=count) for label, count in result.skipped],
        notes=list(result.notes),
        excluded=result.excluded,
        since=result.since,
        older=result.older,
    )


@router.get("/imports")
def list_imports(user_id: CurrentUserId, repo: Ledger) -> list[ImportSummaryOut]:
    return [
        ImportSummaryOut(
            id=row.id,
            source=row.source,
            file_name=row.file_name,
            trades_read=row.trades_read,
            trades_inserted=row.trades_inserted,
            created_at=row.created_at,
        )
        for row in repo.list_imports(user_id)
    ]


@router.delete(
    "/imports/{import_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def delete_import(import_id: str, user_id: CurrentUserId, repos: ImportRepos) -> Response:
    try:
        parsed_id = uuid.UUID(import_id)
        imports.delete_import(repos, user_id, parsed_id)
    except (ValueError, imports.ImportNotFoundError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Importação não encontrada.") from None
    except imports.ImportInUseError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/portfolio")
def portfolio(
    *,
    user_id: CurrentUserId,
    repo: Ledger,
    asset_repo: Assets,
    allocation_repo: Allocation,
    holding_repo: Holdings,
    more: Annotated[PortfolioExtras, Depends()],
    today: Today,
    provider: Annotated[QuoteProvider, Depends(get_quote_provider)],
    quotes: Annotated[bool, Query(description="Busca cotações (envia só os tickers)")] = False,
    x_carteira_client: Annotated[str | None, Header()] = None,
    sec_fetch_site: Annotated[str | None, Header()] = None,
) -> PreviewOut:
    if quotes:
        # Buscar cotações envia dados a terceiro: exige o mesmo anti-CSRF das mutações,
        # para um site externo não disparar isso abrindo a URL com o cookie da sessão.
        require_web_client(x_carteira_client, sec_fetch_site)
    try:
        result = imports.load_portfolio(repo, user_id)
    except DomainError as exc:  # pragma: no cover - o ledger é validado em cada importação
        raise _unprocessable(str(exc)) from None
    classes = load_classes(asset_repo, user_id)
    settings = load_settings(more.settings, user_id, classes)
    known = set(repo.currencies_of(user_id, (s.ticker for s in settings)))
    events = tuple(more.income.list_events(user_id))
    codes = {event.ticker for event in events} | set(result.state.positions)
    return build_portfolio_response(
        result,
        quotes=quotes,
        provider=provider,
        classes=classes,
        targets=load_targets(allocation_repo, user_id, classes),
        holdings=list_holdings(holding_repo, user_id, classes),
        metrics=MetricsInput(
            income_events=events,
            ceilings=ceilings(settings),
            targets=ticker_targets(settings, classes, known),
            today=today,
            groups=income_groups(more.groups, user_id, codes),
            months_held=months_held(result.entries, sorted(result.state.positions), today),
        ),
    )


class ValuePointOut(BaseModel):
    date: date
    invested: str
    market_value: str
    income: str
    without_price: int
    # Ganho de capital se vendesse tudo nesse dia: mercado menos aplicado (e % do aplicado).
    gain: str
    gain_pct: str | None
    # Dinheiro novo acumulado até o dia: compras com custos menos o líquido das vendas.
    contributed: str
    # Quantidade do ativo no dia: só com `ticker` (a tela do ativo); senão, nulo.
    quantity: str | None = None


class ValueHistoryOut(BaseModel):
    currency: str
    asset_class: str | None
    quotes_requested: bool
    points: list[ValuePointOut]


@router.get("/portfolio/value-history", dependencies=[Depends(require_web_client)])
def value_history(
    *,
    user_id: CurrentUserId,
    gate: Annotated[ReportGate, Depends(get_series_gate)],
    repo: Ledger,
    asset_repo: Assets,
    more: Annotated[PortfolioExtras, Depends()],
    prices: Annotated[PriceHistoryRepository, Depends(price_history)],
    today: Today,
    quote_provider: Annotated[QuoteProvider, Depends(get_quote_provider)],
    history_provider: Annotated[PriceHistoryProvider, Depends(get_history_provider)],
    currency: Literal["BRL", "USD"] = "BRL",
    asset_class: ClassName | None = None,
    custom_class: Annotated[
        uuid.UUID | None, Query(description="Classe criada pela pessoa, com a base")
    ] = None,
    ticker: Annotated[str | None, Query(min_length=1, max_length=12)] = None,
    quotes: Annotated[bool, Query(description="Busca preços (envia só os tickers)")] = False,
) -> ValueHistoryOut:
    """Aplicado, valor de mercado e proventos (de uma classe ou de um ativo, `ticker`) a cada
    pregão dos últimos 5 anos (uma sexta por semana antes disso) e hoje, recalculados do
    ledger.

    Sempre com o header anti-CSRF e uma série por pessoa de cada vez (poucas no processo).
    Com `quotes=true`, completa o cache global de fechamentos públicos e usa a cotação de
    agora no último ponto; sem, nem o cache é lido (vale o custo).
    """
    money = Currency(currency)
    chosen = chosen_class(asset_repo, user_id, asset_class, custom_class, [money])
    try:
        code = None if ticker is None else normalize_ticker(ticker)
    except DomainError as exc:
        raise _unprocessable(str(exc)) from None
    sources = value_history_cases.Sources(
        ledger=repo,
        assets=asset_repo,
        income=more.income,
        prices=prices,
        history=history_provider if quotes else None,
        quotes=quote_provider if quotes else None,
    )
    try:
        with gate.slot(user_id):
            points = value_history_cases.load_value_history(
                sources, user_id, currency=money, asset_class=chosen, today=today, ticker=code
            )
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "A evolução já está sendo montada. Aguarde."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except value_history_cases.TooManyAssetsError as exc:
        raise _unprocessable(str(exc)) from None
    except (DomainError, ArithmeticError):
        raise _unprocessable("Não foi possível montar a evolução com os dados salvos.") from None
    return ValueHistoryOut(
        currency=money,
        asset_class=asset_class,
        quotes_requested=quotes,
        points=[
            ValuePointOut(
                date=point.point_date,
                invested=money_out(point.invested),
                market_value=money_out(point.market_value),
                income=money_out(point.income),
                without_price=point.without_price,
                gain=money_out(point.gain),
                gain_pct=pct_out(point.gain_pct),
                contributed=money_out(point.contributed or Money.zero(point.currency)),
                quantity=plain(point.quantity) if code is not None else None,
            )
            for point in points
        ],
    )


class ContributionOut(BaseModel):
    ticker: str
    asset_class: str
    custom_class: CustomClassRef | None = None
    # Valor no início e no fim, dinheiro novo e proventos do período, em reais ou dólares.
    start: str
    end: str
    money_in: str
    income: str
    # fim - início - dinheiro novo + proventos.
    gain: str
    # Quanto o ganho passou do que o mesmo dinheiro, nos mesmos dias, renderia no CDI e no IPCA;
    # nulo em dólar, sem as cotações ou sem o índice.
    above_cdi: str | None = None
    above_ipca: str | None = None


def _contribution_out(row: value_history_cases.AssetContribution) -> ContributionOut:
    return ContributionOut(
        ticker=row.contribution.ticker,
        asset_class=row.asset_class.value,
        custom_class=custom_ref(row.asset_class),
        start=money_out(row.contribution.start),
        end=money_out(row.contribution.end),
        money_in=money_out(row.contribution.money_in),
        income=money_out(row.contribution.income),
        gain=money_out(row.contribution.gain),
        above_cdi=None if row.above_cdi is None else cents(row.above_cdi),
        above_ipca=None if row.above_ipca is None else cents(row.above_ipca),
    )


class ContributionsOut(BaseModel):
    currency: str
    year: int | None
    quotes_requested: bool
    start: date | None
    end: date
    assets: list[ContributionOut]


@router.get("/portfolio/contributions", dependencies=[Depends(require_web_client)])
def portfolio_contributions(
    *,
    user_id: CurrentUserId,
    gate: Annotated[ReportGate, Depends(get_contributions_gate)],
    repo: Ledger,
    asset_repo: Assets,
    more: Annotated[PortfolioExtras, Depends()],
    prices: Annotated[PriceHistoryRepository, Depends(price_history)],
    today: Today,
    quote_provider: Annotated[QuoteProvider, Depends(get_quote_provider)],
    history_provider: Annotated[PriceHistoryProvider, Depends(get_history_provider)],
    indexes: Annotated[Indexes, Depends()],
    currency: Literal["BRL", "USD"] = "BRL",
    year: Annotated[int | None, Query(ge=1900, description="Sem ano: desde o começo")] = None,
    since: Annotated[
        date | None, Query(description="Do fim desse dia até hoje (no lugar do ano)")
    ] = None,
    quotes: Annotated[bool, Query(description="Busca preços (envia só os tickers)")] = False,
) -> ContributionsOut:
    """De onde veio o resultado: ganho de cada ativo no ano (de 31/12 do ano anterior até
    31/12 ou hoje), desde uma data ou desde o começo, com a mesma base da evolução (ledger e
    fechamentos públicos; sem `quotes`, vale o custo). Mesma fila da série, uma por pessoa
    por vez.
    """
    if year is not None and year > today.year:
        raise _unprocessable("Esse ano ainda não começou.")
    if since is not None and (year is not None or not date(1900, 1, 1) <= since < today):
        raise _unprocessable("Escolha o ano ou uma data anterior a hoje.")
    money = Currency(currency)
    start = since if year is None else date(year - 1, 12, 31)
    end = today if year is None else min(date(year, 12, 31), today)
    sources = value_history_cases.Sources(
        ledger=repo,
        assets=asset_repo,
        income=more.income,
        prices=prices,
        history=history_provider if quotes else None,
        quotes=quote_provider if quotes else None,
    )
    try:
        with gate.slot(user_id):
            cdi, ipca = indexes.load(money, today) if quotes else ({}, {})
            rows = value_history_cases.load_contributions(
                sources,
                user_id,
                currency=money,
                start=start,
                end=end,
                today=today,
                rates=cdi,
                ipca=ipca,
            )
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "A conta já está sendo montada. Aguarde."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except value_history_cases.TooManyAssetsError as exc:
        raise _unprocessable(str(exc)) from None
    except (DomainError, ArithmeticError):
        raise _unprocessable("Não foi possível montar a conta com os dados salvos.") from None
    return ContributionsOut(
        currency=money,
        year=year,
        quotes_requested=quotes,
        start=start,
        end=end,
        assets=[_contribution_out(row) for row in rows],
    )


class MonthGainsOut(BaseModel):
    month: str
    assets: list[ContributionOut]


class MonthlyGainsOut(BaseModel):
    currency: str
    quotes_requested: bool
    months: list[MonthGainsOut]


@router.get("/portfolio/monthly-gains", dependencies=[Depends(require_web_client)])
def portfolio_monthly_gains(
    *,
    user_id: CurrentUserId,
    gate: Annotated[ReportGate, Depends(get_monthly_gains_gate)],
    repo: Ledger,
    asset_repo: Assets,
    more: Annotated[PortfolioExtras, Depends()],
    prices: Annotated[PriceHistoryRepository, Depends(price_history)],
    today: Today,
    quote_provider: Annotated[QuoteProvider, Depends(get_quote_provider)],
    history_provider: Annotated[PriceHistoryProvider, Depends(get_history_provider)],
    currency: Literal["BRL", "USD"] = "BRL",
    months: Annotated[int, Query(ge=1, le=24)] = 12,
    quotes: Annotated[bool, Query(description="Busca preços (envia só os tickers)")] = False,
) -> MonthlyGainsOut:
    """O ganho de cada ativo mês a mês (valor no fim, menos o do começo, menos o dinheiro novo,
    mais os proventos), o mês atual por último e até hoje. Mesma base de `contributions`."""
    money = Currency(currency)
    sources = value_history_cases.Sources(
        ledger=repo,
        assets=asset_repo,
        income=more.income,
        prices=prices,
        history=history_provider if quotes else None,
        quotes=quote_provider if quotes else None,
    )
    try:
        with gate.slot(user_id):
            found = value_history_cases.load_monthly_gains(
                sources, user_id, currency=money, months=months, today=today
            )
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "A conta já está sendo montada. Aguarde."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except value_history_cases.TooManyAssetsError as exc:
        raise _unprocessable(str(exc)) from None
    except (DomainError, ArithmeticError):
        raise _unprocessable("Não foi possível montar a conta com os dados salvos.") from None
    return MonthlyGainsOut(
        currency=money,
        quotes_requested=quotes,
        months=[
            MonthGainsOut(
                month=str(item.month), assets=[_contribution_out(row) for row in item.assets]
            )
            for item in found
        ],
    )


@router.get("/portfolio/history")
def portfolio_history(
    *,
    user_id: CurrentUserId,
    repo: Ledger,
    asset_repo: Assets,
    today: Today,
    asset_class: ClassName | None = None,
    custom_class: Annotated[
        uuid.UUID | None, Query(description="Classe criada pela pessoa, com a base")
    ] = None,
) -> list[MonthFlowOut]:
    """Aportes do mês (compras com custos, vendas líquidas) e valor aplicado, por moeda; com
    `asset_class`, só os ativos dela."""
    chosen = chosen_class(asset_repo, user_id, asset_class, custom_class, list(Currency))
    try:
        flows = history.load_history(
            repo, user_id, today, of=None if chosen is None else (asset_repo, chosen)
        )
    except (DomainError, ArithmeticError):
        raise _unprocessable("Não foi possível montar a evolução com os dados salvos.") from None
    return [
        MonthFlowOut(
            month=str(flow.month),
            currency=flow.currency,
            bought=money_out(flow.bought),
            sold=money_out(flow.sold),
            invested=money_out(flow.invested),
        )
        for flow in flows
    ]


class IssueOut(BaseModel):
    kind: Literal[
        "cost_pending",
        "zero_cost",
        "ticker_change",
        "sale_shortfall",
        "price_outlier",
        "value_outlier",
        "round_trip",
        "loan_return",
        "income_without_position",
        "income_quantity_mismatch",
    ]
    ticker: str
    other: str | None
    trade_id: uuid.UUID | None
    trade_date: date | None
    price: str | None
    currency: str | None
    close: str | None
    deviation: str | None
    # Avisos de provento (ADR 0023): o provento, as datas, a quantidade gravada e a do ledger.
    # Venda maior que a posição: `quantity` é a vendida e `held`, a que havia para vender.
    income_id: uuid.UUID | None = None
    pay_date: date | None = None
    ex_date: date | None = None
    quantity: str | None = None
    held: str | None = None
    # Saiu e voltou: a compra que devolve a venda (`trade_id`) e o dia dela.
    other_id: uuid.UUID | None = None
    back_on: date | None = None
    out_on: date | None = None  # volta de empréstimo: quando as ações saíram sem preço
    # Aviso que se pode confirmar ("está certo assim"): devolver em POST /portfolio/issues/confirm.
    fingerprint: str | None = None


class IssuesOut(BaseModel):
    items: list[IssueOut]
    prices_checked: bool
    confirmed: int = 0  # avisos confirmados pela pessoa e escondidos


class ConfirmIssueIn(BaseModel):
    kind: Literal[
        "price_outlier",
        "value_outlier",
        "round_trip",
        "loan_return",
        "income_without_position",
        "income_quantity_mismatch",
    ]
    ref_id: uuid.UUID
    fingerprint: str = Field(min_length=1, max_length=issues_cases.MAX_FINGERPRINT)


@router.post(
    "/portfolio/issues/confirm",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def confirm_issue(body: ConfirmIssueIn, user_id: CurrentUserId, repo: Ledger) -> Response:
    """Confirma um aviso de valor, preço ou provento: some até o lançamento mudar."""
    try:
        issues_cases.confirm_issue(repo, user_id, body.kind, body.ref_id, body.fingerprint)
    except issues_cases.IssueRefNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/portfolio/issues/confirmations",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def clear_issue_confirmations(user_id: CurrentUserId, repo: Ledger) -> Response:
    """Desfaz as confirmações desta carteira: os avisos voltam a aparecer."""
    repo.clear_confirmations(user_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/portfolio/issues", dependencies=[Depends(require_web_client)])
def portfolio_issues(
    *,
    user_id: CurrentUserId,
    gate: Annotated[ReportGate, Depends(get_issues_gate)],
    repo: Ledger,
    prices: Annotated[PriceHistoryRepository, Depends(price_history)],
    today: Today,
    history_provider: Annotated[PriceHistoryProvider, Depends(get_history_provider)],
    quotes: Annotated[bool, Query(description="Compara os preços (envia só os tickers)")] = False,
) -> IssuesOut:
    """O que deixa o preço médio ou o resultado errado na carteira em uso: custo a
    informar, custo zero, troca de código, venda maior que a posição, valor fora do padrão e,
    com `quotes=true`, preço fora da curva."""
    try:
        with gate.slot(user_id):
            report = issues_cases.load_issues(
                repo, prices, history_provider if quotes else None, user_id, today=today
            )
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "A conferência já está rodando. Aguarde."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except DomainError as exc:
        raise _unprocessable(str(exc)) from None
    except ArithmeticError:
        raise _unprocessable("Valores fora do intervalo aceito.") from None
    return IssuesOut(
        items=[
            IssueOut(
                kind=view.issue.kind.value,
                ticker=view.issue.ticker,
                other=view.issue.other,
                trade_id=view.trade_id,
                trade_date=view.issue.trade_date,
                price=None if view.issue.price is None else plain(view.issue.price.amount),
                currency=None if view.issue.price is None else view.issue.price.currency.value,
                close=None if view.issue.close is None else str(view.issue.close),
                deviation=None if view.issue.deviation is None else str(view.issue.deviation),
                income_id=view.income_id,
                pay_date=view.issue.pay_date,
                ex_date=view.issue.ex_date,
                quantity=None if view.issue.quantity is None else plain(view.issue.quantity),
                held=None if view.issue.held is None else plain(view.issue.held),
                other_id=view.other_id,
                back_on=view.issue.back_on,
                out_on=view.issue.out_on,
                fingerprint=fingerprint(view.issue)
                if view.issue.kind in CONFIRMABLE and issues_cases.ref_of(view) is not None
                else None,
            )
            for view in report.items
        ],
        prices_checked=report.prices_checked,
        confirmed=report.confirmed,
    )
