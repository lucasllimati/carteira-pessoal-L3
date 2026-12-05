"""Renda fixa e outros: investimentos acompanhados pelo valor e seus movimentos.

Sempre do usuário da sessão. Investimento ou movimento de outra pessoa (ou id
inválido) = 404. Excluir movimento importado = 409 (sai desfazendo a importação).
"""

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Response, status
from pydantic import BaseModel, Field

from carteira.adapters.persistence.repositories import (
    AuditRepository,
    HoldingRepository,
    IndexRateRepository,
    LedgerRepository,
)
from carteira.api.deps import (
    CurrentPortfolio,
    CurrentUserId,
    MainPortfolio,
    Today,
    audit,
    get_rate_provider,
    holdings,
    index_rates,
    ledger,
    require_web_client,
)
from carteira.api.formatting import money_out, pct_out
from carteira.application import benchmark
from carteira.application import holdings as cases
from carteira.domain.benchmark import Comparison, RateProvider
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError
from carteira.domain.holdings import HoldingEntry, HoldingEntryKind, MonthYield
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass

router = APIRouter(prefix="/holdings", tags=["renda fixa e outros"])
Holdings = Annotated[HoldingRepository, Depends(holdings)]
Ledger = Annotated[LedgerRepository, Depends(ledger)]
Audit = Annotated[AuditRepository, Depends(audit)]
IndexRates = Annotated[IndexRateRepository, Depends(index_rates)]
Rates = Annotated[RateProvider | None, Depends(get_rate_provider)]
_NOT_FOUND = "Investimento não encontrado."
_SERIES_MONTHS = 24

ClassName = Literal[
    "acoes",
    "fiis",
    "etfs",
    "bdrs",
    "stocks",
    "etfs_exterior",
    "reits",
    "renda_fixa",
    "tesouro",
    "fundos",
    "cripto",
    "caixa",
    "outros",
]


class FirstEntryIn(BaseModel):
    entry_date: date
    kind: Literal["deposit", "balance"] = "deposit"
    amount: Decimal = Field(ge=0, max_digits=20, decimal_places=2)


class HoldingIn(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    asset_class: ClassName
    currency: Literal["BRL", "USD"] = "BRL"
    institution: str | None = Field(default=None, max_length=200)
    is_emergency_reserve: bool = False
    maturity_date: date | None = None
    rate_label: str | None = Field(default=None, max_length=40)
    first_entry: FirstEntryIn | None = None

    def to_draft(self) -> cases.HoldingDraft:
        return cases.HoldingDraft(
            name=self.name,
            asset_class=AssetClass(self.asset_class),
            currency=Currency(self.currency),
            institution=self.institution,
            is_emergency_reserve=self.is_emergency_reserve,
            maturity_date=self.maturity_date,
            rate_label=self.rate_label,
        )


class EntryIn(BaseModel):
    entry_date: date
    kind: Literal["deposit", "withdrawal", "balance", "close"]
    amount: Decimal = Field(ge=0, max_digits=20, decimal_places=2)


class HoldingOut(BaseModel):
    id: uuid.UUID
    name: str
    asset_class: str
    currency: str
    institution: str | None
    is_emergency_reserve: bool
    imported: bool
    current_value: str
    deposits: str
    withdrawals: str
    yield_amount: str
    yield_pct: str | None
    as_of: date | None
    closed: bool
    entries: int
    incomplete: bool  # resgate sem aplicação conhecida: rendimento desconhecido
    maturity_date: date | None
    rate_label: str | None


class EntryOut(BaseModel):
    id: uuid.UUID
    entry_date: date
    kind: str
    amount: str
    imported: bool
    created_at: datetime


class MonthYieldOut(BaseModel):
    month: str
    amount: str
    pct: str | None
    known: bool


class ComparisonOut(BaseModel):
    """Rendimento contra o CDI nos mesmos dias (de um saldo informado a outro)."""

    start: date
    end: date
    yield_pct: str
    cdi_pct: str
    pct_of_cdi: str | None


class HoldingVsCdiOut(BaseModel):
    last: ComparisonOut | None  # o período mais recente entre saldos
    twelve_months: ComparisonOut | None  # períodos que terminam nos últimos 365 dias


class HoldingDetailOut(BaseModel):
    holding: HoldingOut
    entries: list[EntryOut]
    monthly: list[MonthYieldOut]
    # Só em reais e com saldos informados; nulo se o CDI não estiver disponível.
    vs_cdi: HoldingVsCdiOut | None = None


class CreatedOut(BaseModel):
    id: uuid.UUID


def holding_out(view: cases.HoldingView) -> HoldingOut:
    summary = view.summary
    return HoldingOut(
        id=view.id,
        name=view.name,
        asset_class=view.asset_class.value,
        currency=view.currency.value,
        institution=view.institution,
        is_emergency_reserve=view.is_emergency_reserve,
        imported=view.imported,
        current_value=money_out(summary.current_value),
        deposits=money_out(summary.deposits),
        withdrawals=money_out(summary.withdrawals),
        yield_amount=money_out(summary.yield_amount),
        yield_pct=pct_out(summary.yield_pct),
        as_of=summary.as_of,
        closed=summary.closed,
        entries=len(view.entries),
        incomplete=summary.incomplete,
        maturity_date=view.maturity_date,
        rate_label=view.rate_label,
    )


def comparison_out(item: Comparison | None) -> ComparisonOut | None:
    if item is None:
        return None
    return ComparisonOut(
        start=item.start,
        end=item.end,
        yield_pct=pct_out(item.yield_pct) or "0.00",
        cdi_pct=pct_out(item.benchmark_pct) or "0.00",
        pct_of_cdi=pct_out(item.pct_of_benchmark),
    )


def vs_cdi_out(item: benchmark.HoldingVsCdi | None) -> HoldingVsCdiOut | None:
    if item is None or (item.last is None and item.twelve_months is None):
        return None
    return HoldingVsCdiOut(
        last=comparison_out(item.last), twelve_months=comparison_out(item.twelve_months)
    )


def rates_for(
    repo: IndexRateRepository, provider: RateProvider | None, today: date
) -> benchmark.RatesFor:
    return lambda start, end: benchmark.cdi_rates(repo, provider, start, end, today)


def month_yield_out(item: MonthYield) -> MonthYieldOut:
    return MonthYieldOut(
        month=str(item.month),
        amount=money_out(item.amount),
        pct=pct_out(item.pct),
        known=item.known,
    )


def _parse_id(raw: str) -> uuid.UUID:
    try:
        return uuid.UUID(raw)
    except ValueError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None


def _unprocessable(exc: DomainError) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc))


_RESERVE_ONLY_IN_MAIN = (
    "A reserva de emergência fica só na carteira principal. Use a principal para marcar "
    "este investimento como reserva."
)


def _reserve_only_in_main(body: "HoldingIn", portfolio_id: object, main_id: object) -> None:
    """A tela da reserva e `/reserve` usam só a principal (ADR 0009): marcado noutra
    carteira, o investimento sairia do patrimônio dela e não entraria na reserva."""
    if body.is_emergency_reserve and portfolio_id != main_id:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, _RESERVE_ONLY_IN_MAIN)


@router.get("")
def list_holdings(user_id: CurrentUserId, repo: Holdings) -> list[HoldingOut]:
    return [holding_out(view) for view in cases.list_holdings(repo, user_id)]


@router.post("", status_code=status.HTTP_201_CREATED, dependencies=[Depends(require_web_client)])
def create_holding(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: HoldingIn,
    user_id: CurrentUserId,
    repo: Holdings,
    ledger_repo: Ledger,
    audit_repo: Audit,
    portfolio_id: CurrentPortfolio,
    main_id: MainPortfolio,
) -> CreatedOut:
    _reserve_only_in_main(body, portfolio_id, main_id)
    try:
        draft = body.to_draft()
        first = (
            None
            if body.first_entry is None
            else HoldingEntry(
                body.first_entry.entry_date,
                HoldingEntryKind(body.first_entry.kind),
                Money(body.first_entry.amount, draft.currency),
            )
        )
        holding_id = cases.create_holding(repo, ledger_repo, audit_repo, user_id, draft, first)
    except DomainError as exc:
        raise _unprocessable(exc) from None
    return CreatedOut(id=holding_id)


@router.get("/{holding_id}")
def get_holding(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    holding_id: str,
    user_id: CurrentUserId,
    repo: Holdings,
    today: Today,
    rate_repo: IndexRates,
    provider: Rates,
) -> HoldingDetailOut:
    try:
        view = cases.get_holding(repo, user_id, _parse_id(holding_id))
    except cases.HoldingNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    month = YearMonth.from_date(today)
    monthly = [m for m in view.monthly(month) if m.month > month.shift(-_SERIES_MONTHS)]
    return HoldingDetailOut(
        holding=holding_out(view),
        entries=[
            EntryOut(
                id=e.id,
                entry_date=e.entry.entry_date,
                kind=e.entry.kind.value,
                amount=money_out(e.entry.amount),
                imported=e.imported,
                created_at=e.created_at,
            )
            for e in sorted(
                view.entries, key=lambda e: (e.entry.entry_date, e.created_at), reverse=True
            )
        ],
        monthly=[month_yield_out(item) for item in monthly],
        vs_cdi=vs_cdi_out(
            benchmark.holding_vs_cdi(view, rates_for(rate_repo, provider, today), today)
        ),
    )


@router.put(
    "/{holding_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def update_holding(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    holding_id: str,
    body: HoldingIn,
    user_id: CurrentUserId,
    repo: Holdings,
    ledger_repo: Ledger,
    audit_repo: Audit,
    portfolio_id: CurrentPortfolio,
    main_id: MainPortfolio,
) -> Response:
    _reserve_only_in_main(body, portfolio_id, main_id)
    try:
        cases.update_holding(
            repo, ledger_repo, audit_repo, user_id, _parse_id(holding_id), body.to_draft()
        )
    except cases.HoldingNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except DomainError as exc:
        raise _unprocessable(exc) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete(
    "/{holding_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def delete_holding(
    holding_id: str, user_id: CurrentUserId, repo: Holdings, ledger_repo: Ledger, audit_repo: Audit
) -> Response:
    try:
        cases.delete_holding(repo, ledger_repo, audit_repo, user_id, _parse_id(holding_id))
    except cases.HoldingNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post(
    "/{holding_id}/entries",
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_web_client)],
)
def add_entry(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    holding_id: str,
    body: EntryIn,
    user_id: CurrentUserId,
    repo: Holdings,
    ledger_repo: Ledger,
    audit_repo: Audit,
) -> CreatedOut:
    parsed = _parse_id(holding_id)
    row = repo.get(user_id, parsed)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND)
    try:
        entry = HoldingEntry(
            body.entry_date, HoldingEntryKind(body.kind), Money(body.amount, Currency(row.currency))
        )
        entry_id = cases.add_entry(repo, ledger_repo, audit_repo, user_id, parsed, entry)
    except cases.HoldingNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, _NOT_FOUND) from None
    except DomainError as exc:
        raise _unprocessable(exc) from None
    return CreatedOut(id=entry_id)


@router.delete(
    "/{holding_id}/entries/{entry_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def delete_entry(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    holding_id: str,
    entry_id: str,
    user_id: CurrentUserId,
    repo: Holdings,
    ledger_repo: Ledger,
    audit_repo: Audit,
) -> Response:
    try:
        cases.delete_entry(
            repo, ledger_repo, audit_repo, user_id, _parse_id(holding_id), _parse_id(entry_id)
        )
    except (cases.HoldingNotFoundError, cases.HoldingEntryNotFoundError):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Movimento não encontrado.") from None
    except cases.ImportedEntryError as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None
    return Response(status_code=status.HTTP_204_NO_CONTENT)
