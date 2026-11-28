"""Proventos: extrato, visão geral (indicadores, meses, ranking) e cadastro manual.

Sempre do usuário da sessão. Provento de outra pessoa (ou id inválido) = 404.
Excluir provento importado = 409 (sai desfazendo a importação).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, StringConstraints, model_validator

from carteira.adapters.market_data.b3_income import B3IncomeProvider
from carteira.adapters.persistence.repositories import (
    AssetRepository,
    AuditRepository,
    IncomeRepository,
    LedgerRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    Today,
    assets,
    audit,
    income,
    ledger,
    require_web_client,
)
from carteira.api.formatting import cents, money_out, pct_out, plain
from carteira.api.report_gate import ReportBusyError, ReportGate, get_income_sync_gate
from carteira.api.routes.holdings import ClassName
from carteira.application import income as income_cases
from carteira.application import income_analysis as analysis_cases
from carteira.application import income_auto as auto_cases
from carteira.application.allocation import resolve_classes
from carteira.application.imports import load_portfolio
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.income_auto import AnnouncementProvider
from carteira.domain.money import Currency, Money

router = APIRouter(prefix="/income", tags=["proventos"])
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Income = Annotated[IncomeRepository, Depends(income)]
Audit = Annotated[AuditRepository, Depends(audit)]
Assets = Annotated[AssetRepository, Depends(assets)]
# Até 50 valores por filtro repetido (?kind=...&kind=...), cada um no formato do campo:
# consulta de tamanho limitado e nada fora dos tipos, classes e tickers conhecidos.
KindName = Literal["dividendo", "jcp", "rendimento", "outro"]
TickerFilter = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=12)]
_UNREADABLE = "Não foi possível montar a análise com os dados salvos."
_NOT_FOUND = "Provento não encontrado."


class IncomeIn(BaseModel):
    pay_date: date
    ticker: str = Field(min_length=1, max_length=12)
    kind: Literal["dividendo", "jcp", "rendimento", "outro"]
    amount: Decimal = Field(gt=0, max_digits=20, decimal_places=2)
    currency: Literal["BRL", "USD"] = "BRL"
    ex_date: date | None = None
    quantity: Decimal | None = Field(default=None, gt=0, max_digits=28, decimal_places=10)

    @model_validator(mode="after")
    def _ex_date_before_payment(self) -> "IncomeIn":
        if self.ex_date is not None and self.ex_date > self.pay_date:
            raise ValueError("A data com não pode ser depois do pagamento.")
        return self

    def to_event(self) -> IncomeEvent:
        return IncomeEvent(
            pay_date=self.pay_date,
            ticker=self.ticker,
            kind=IncomeKind(self.kind),
            amount=Money(self.amount, Currency(self.currency)),
            ex_date=self.ex_date,
            quantity=self.quantity,
        )


class IncomeEventOut(BaseModel):
    id: uuid.UUID
    pay_date: date
    ex_date: date | None
    ticker: str
    kind: str
    amount: str
    quantity: str | None
    currency: str
    source: Literal["manual", "import", "auto"]
    # Só nos estimados (`auto`): o bruto antes do IRRF; `amount` é o líquido.
    gross_amount: str | None
    import_file_name: str | None
    created_at: datetime


class IncomeSummaryOut(BaseModel):
    currency: str
    total: str
    last_12_months: str
    monthly_average: str
    this_month: str
    previous_month: str


class MonthIncomeOut(BaseModel):
    month: str
    currency: str
    amount: str


class TickerIncomeOut(BaseModel):
    ticker: str
    currency: str
    last_12_months: str
    total: str
    yield_on_cost: str | None


class IncomeOverviewOut(BaseModel):
    summary: list[IncomeSummaryOut]
    months: list[MonthIncomeOut]
    tickers: list[TickerIncomeOut]
    events: list[IncomeEventOut]


class CreatedOut(BaseModel):
    id: uuid.UUID


def _event_out(view: income_cases.IncomeView) -> IncomeEventOut:
    event = view.event
    return IncomeEventOut(
        id=view.id,
        pay_date=event.pay_date,
        ex_date=event.ex_date,
        ticker=event.ticker,
        kind=event.kind.value,
        amount=money_out(event.amount),
        quantity=plain(event.quantity) if event.quantity is not None else None,
        currency=event.amount.currency,
        source="auto" if view.origin == "auto" else "import" if view.import_id else "manual",
        gross_amount=cents(view.gross_amount) if view.gross_amount is not None else None,
        import_file_name=view.import_file_name,
        created_at=view.created_at,
    )


class CurrencyTotalOut(BaseModel):
    currency: str
    total: str
    monthly_average: str


class GroupOut(BaseModel):
    key: str
    currency: str
    total: str
    monthly_average: str
    share_pct: str
    months_paid: int


class AnalysisOut(BaseModel):
    start: str
    end: str
    months_count: int
    totals: list[CurrencyTotalOut]
    by_month: list[MonthIncomeOut]
    by_kind: list[GroupOut]
    by_class: list[GroupOut]
    by_ticker: list[GroupOut]
    available_kinds: list[str]
    available_classes: list[str]
    available_tickers: list[str]


def _group_out(group: analysis_cases.IncomeGroup) -> GroupOut:
    return GroupOut(
        key=group.key,
        currency=group.currency.value,
        total=money_out(group.total),
        monthly_average=money_out(group.monthly_average),
        share_pct=cents(group.share * 100),
        months_paid=group.months_paid,
    )


def _month_param(text: str | None, fallback: YearMonth) -> YearMonth:
    if text is None:
        return fallback
    try:
        return YearMonth.parse(text)
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.get("/analysis")
def analysis(  # noqa: PLR0917 - repositórios e os filtros da consulta
    user_id: CurrentUserId,
    repo: Ledger,
    income_repo: Income,
    asset_repo: Assets,
    today: Today,
    start: Annotated[str | None, Query(max_length=7)] = None,
    end: Annotated[str | None, Query(max_length=7)] = None,
    kind: Annotated[list[KindName], Query(max_length=50)] = [],  # noqa: B006 - FastAPI copia
    asset_class: Annotated[list[ClassName], Query(max_length=50)] = [],  # noqa: B006
    ticker: Annotated[list[TickerFilter], Query(max_length=50)] = [],  # noqa: B006
) -> AnalysisOut:
    """Proventos da carteira em uso com filtros (período AAAA-MM, tipo, classe, ativo):
    totais e média mensal do período, mês a mês e agrupamentos. Padrão: últimos 12 meses."""
    first, last = analysis_cases.default_period(today)
    filters = analysis_cases.IncomeFilters(
        _month_param(start, first),
        _month_param(end, last),
        kinds=frozenset(kind),
        classes=frozenset(asset_class),
        tickers=frozenset(t.upper() for t in ticker),
    )
    try:
        events = [view.event for view in income_cases.list_income(income_repo, repo, user_id)]
        pairs = {(event.ticker, event.amount.currency) for event in events}
        classes = resolve_classes(
            sorted(pairs, key=lambda p: (p[0], p[1].value)), asset_repo.classes(user_id)
        )
        result = analysis_cases.analyze_income(events, classes, filters)
    except analysis_cases.InvalidPeriodError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except (DomainError, ArithmeticError, ValueError):
        # Dado antigo fora das regras atuais não pode virar 500 nem expor texto interno.
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, _UNREADABLE) from None
    return AnalysisOut(
        start=str(result.start),
        end=str(result.end),
        months_count=result.months_count,
        totals=[
            CurrencyTotalOut(
                currency=currency.value,
                total=money_out(item.total),
                monthly_average=money_out(item.monthly_average),
            )
            for currency, item in result.totals.items()
        ],
        by_month=[
            MonthIncomeOut(
                month=str(m.month), currency=m.currency.value, amount=money_out(m.amount)
            )
            for m in result.by_month
        ],
        by_kind=[_group_out(g) for g in result.by_kind],
        by_class=[_group_out(g) for g in result.by_class],
        by_ticker=[_group_out(g) for g in result.by_ticker],
        available_kinds=result.available_kinds,
        available_classes=result.available_classes,
        available_tickers=result.available_tickers,
    )


@router.get("")
def overview(
    user_id: CurrentUserId, repo: Ledger, income_repo: Income, today: Today
) -> IncomeOverviewOut:
    try:
        views = income_cases.list_income(income_repo, repo, user_id)
        state = load_portfolio(repo, user_id).state
        costs = {ticker: position.total_cost for ticker, position in state.positions.items()}
        data = income_cases.income_overview([view.event for view in views], costs, today)
    except (DomainError, ArithmeticError):
        # Dado antigo fora das regras atuais não pode travar a tela inteira com um 500.
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível montar os proventos com os dados salvos.",
        ) from None
    return IncomeOverviewOut(
        summary=[
            IncomeSummaryOut(
                currency=item.currency,
                total=money_out(item.total),
                last_12_months=money_out(item.last_12_months),
                monthly_average=money_out(item.monthly_average),
                this_month=money_out(item.this_month),
                previous_month=money_out(item.previous_month),
            )
            for item in data.summaries.values()
        ],
        months=[
            MonthIncomeOut(month=str(m.month), currency=m.currency, amount=money_out(m.amount))
            for m in data.months
        ],
        tickers=[
            TickerIncomeOut(
                ticker=t.ticker,
                currency=t.currency,
                last_12_months=money_out(t.last_12_months),
                total=money_out(t.total),
                yield_on_cost=pct_out(t.yield_on_cost),
            )
            for t in data.tickers
        ],
        events=[_event_out(view) for view in views],
    )


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_web_client)])
def create_income(
    body: IncomeIn, user_id: CurrentUserId, repo: Ledger, income_repo: Income, audit_repo: Audit
) -> CreatedOut:
    try:
        event = body.to_event()
        return CreatedOut(
            id=income_cases.create_income(income_repo, repo, audit_repo, user_id, event)
        )
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.delete(
    "/{event_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def delete_income(
    event_id: str, user_id: CurrentUserId, repo: Ledger, income_repo: Income, audit_repo: Audit
) -> Response:
    try:
        parsed = uuid.UUID(event_id)
        income_cases.delete_income(income_repo, repo, audit_repo, user_id, parsed)
    except (ValueError, income_cases.IncomeNotFoundError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except income_cases.ImportedIncomeError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


_PROVIDER: B3IncomeProvider | None = None


def get_income_provider() -> AnnouncementProvider:
    """Um por processo, criado na primeira busca (substituível nos testes)."""
    global _PROVIDER  # noqa: PLW0603 - cliente HTTP e executor reaproveitados
    if _PROVIDER is None:
        _PROVIDER = B3IncomeProvider()
    return _PROVIDER


class AutoSyncOut(BaseModel):
    created: int
    already: int
    without_position: int
    ignored: int
    failed: list[str]


@router.post("/auto-sync", dependencies=[Depends(require_web_client)])
def auto_sync(  # noqa: PLR0917 - repositórios, provedor e trava injetados
    user_id: CurrentUserId,
    repo: Ledger,
    income_repo: Income,
    asset_repo: Assets,
    audit_repo: Audit,
    provider: Annotated[AnnouncementProvider, Depends(get_income_provider)],
    gate: Annotated[ReportGate, Depends(get_income_sync_gate)],
) -> AutoSyncOut:
    """Proventos estimados a partir dos anúncios públicos da B3 (ADR 0011), para a
    carteira em uso. Só os códigos de 4 letras das empresas e fundos saem; o valor é a
    quantidade na data com vezes o valor anunciado (JCP com o IRRF da data do crédito)."""
    try:
        with gate.slot(user_id):
            result = auto_cases.sync_income(
                auto_cases.Sources(repo, income_repo, asset_repo, provider), user_id
            )
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "A busca de proventos já está rodando."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except (DomainError, ArithmeticError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    if result.created:
        audit_repo.record(
            user_id, "income.auto_synced", f"{result.created} provento(s) estimado(s) da B3"
        )
    return AutoSyncOut(
        created=result.created,
        already=result.already,
        without_position=result.without_position,
        ignored=result.ignored,
        failed=result.failed,
    )
