"""Conta em dólar da carteira em uso: conversões, saldo, custos e a linha do tempo.

- `GET /dollar-account?quotes=`: tudo da tela Exterior. Com `quotes=true` busca os preços (só os
  tickers saem); a PTAX leva o código da série e as datas.
- `POST /dollar-account/conversions`, `PUT`/`DELETE /dollar-account/conversions/{id}`.
- `GET /dollar-account/conversions/{id}/entries`: lançamentos do banco com o mesmo valor.
- `PUT`/`DELETE /dollar-account/conversions/{id}/entry`: liga ao banco, e solta.

De outra pessoa ou de outra carteira = 404. Anti-CSRF no roteador inteiro.
"""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field, StringConstraints

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    AuditRepository,
    DollarConversionRepository,
    HoldingRepository,
    IncomeRepository,
    LedgerRepository,
    PriceHistoryRepository,
    TaxRepository,
)
from carteira.api.deps import (
    CurrentPortfolio,
    CurrentUserId,
    MainPortfolio,
    Today,
    assets,
    audit,
    dollar_conversions,
    get_ptax_buy_provider,
    get_ptax_provider,
    holdings,
    ledger,
    price_history,
    require_web_client,
    tax,
)
from carteira.api.deps import income as income_repository
from carteira.api.formatting import cents
from carteira.api.report_gate import ReportBusyError, ReportGate, get_dollar_account_gate
from carteira.api.routes.finance import Fin, TransactionOut, finance_errors, transaction_out
from carteira.api.routes.portfolio import get_history_provider, get_quote_provider
from carteira.application import dollar_account as cases
from carteira.application.value_history import Sources, TooManyAssetsError
from carteira.domain.errors import DomainError
from carteira.domain.market import (
    PriceHistoryProvider,
    QuoteProvider,
    UsdBuyRateProvider,
    UsdRateProvider,
)
from carteira.domain.portfolio.dollar_account import Conversion, ConversionSide

router = APIRouter(
    prefix="/dollar-account", tags=["exterior"], dependencies=[Depends(require_web_client)]
)
Repo = Annotated[DollarConversionRepository, Depends(dollar_conversions)]
Audit = Annotated[AuditRepository, Depends(audit)]
_LIMIT = Decimal(10) ** 12
Amount = Annotated[Decimal, Field(gt=0, lt=_LIMIT, decimal_places=2)]
Cost = Annotated[Decimal, Field(ge=0, lt=_LIMIT, decimal_places=2)]
Institution = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=80, pattern=r"^[^\x00]*$"),
]


class ConversionIn(BaseModel):
    converted_on: date
    side: Literal["buy", "sell"]
    brl: Amount
    usd: Amount
    iof: Cost = Decimal(0)
    fee: Cost = Decimal(0)
    institution: Institution | None = None

    def to_domain(self) -> Conversion:
        return Conversion(
            self.converted_on, ConversionSide(self.side), self.brl, self.usd, self.iof, self.fee
        )


class ConversionOut(BaseModel):
    id: uuid.UUID
    converted_on: date
    side: str
    brl: str
    usd: str
    iof: str
    fee: str
    institution: str | None
    entry_id: uuid.UUID | None
    paid_rate: str
    official_rate: str | None
    cost: str | None  # a mais que o dólar oficial
    spread: str | None


class ResultOut(BaseModel):
    put_in: str
    worth: str
    total: str
    asset: str
    dollar: str
    costs: str


class PointOut(BaseModel):
    date: date
    official: str | None
    put_usd: str
    put_brl: str
    worth_usd: str
    worth_brl: str | None
    iof: str
    fee: str
    spread: str | None
    withheld: str | None
    tax: str | None


class DollarAccountOut(BaseModel):
    conversions: list[ConversionOut]
    balance_usd: str
    missing_usd: str
    invested_usd: str
    without_price: int
    income_usd: str
    withheld_brl: str | None
    tax_brl: str | None
    rate: str | None
    rate_date: date | None
    result: ResultOut | None
    other_dollars: bool
    quotes_requested: bool
    points: list[PointOut]


class CreatedOut(BaseModel):
    id: uuid.UUID


class EntryIn(BaseModel):
    entry_id: uuid.UUID


def _maybe(value: Decimal | None) -> str | None:
    return None if value is None else cents(value)


def _rate(value: Decimal) -> str:
    return f"{value:.4f}"


@contextmanager
def _errors() -> Iterator[None]:
    with finance_errors():
        try:
            yield
        except cases.ConversionNotFoundError as exc:
            raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
        except cases.ConversionConflictError as exc:
            raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from None


def _conversion_out(item: cases.ConversionView) -> ConversionOut:
    one, official = item.conversion, item.official
    return ConversionOut(
        id=item.id,
        converted_on=one.day,
        side=one.side.value,
        brl=cents(one.brl),
        usd=cents(one.usd),
        iof=cents(one.iof),
        fee=cents(one.fee),
        institution=item.institution,
        entry_id=item.entry_id,
        paid_rate=_rate(one.paid_rate),
        official_rate=None if official is None else _rate(official),
        cost=None if official is None else cents(one.cost(official)),
        spread=None if official is None else cents(one.spread(official)),
    )


def _point_out(point: cases.Point) -> PointOut:
    return PointOut(
        date=point.day,
        official=None if point.official is None else _rate(point.official),
        put_usd=cents(point.put_usd),
        put_brl=cents(point.put_brl),
        worth_usd=cents(point.worth_usd),
        worth_brl=_maybe(point.worth_brl),
        iof=cents(point.iof),
        fee=cents(point.fee),
        spread=_maybe(point.spread),
        withheld=_maybe(point.withheld),
        tax=_maybe(point.tax),
    )


class _Reading:
    """O que a leitura junta: a carteira em uso e, se ela for a principal, o imposto."""

    def __init__(  # noqa: PLR0917 - injetados pelo FastAPI
        self,
        ledger_repo: Annotated[LedgerRepository, Depends(ledger)],
        asset_repo: Annotated[AssetRepository, Depends(assets)],
        income: Annotated[IncomeRepository, Depends(income_repository)],
        prices: Annotated[PriceHistoryRepository, Depends(price_history)],
        holding_repo: Annotated[HoldingRepository, Depends(holdings)],
        tax_repo: Annotated[TaxRepository, Depends(tax)],
        portfolio_id: CurrentPortfolio,
        main_id: MainPortfolio,
    ) -> None:
        self.ledger, self.assets, self.income = ledger_repo, asset_repo, income
        self.prices, self.holdings = prices, holding_repo
        self.tax = tax_repo if portfolio_id == main_id else None


class _Providers:
    def __init__(
        self,
        quotes: Annotated[QuoteProvider, Depends(get_quote_provider)],
        history: Annotated[PriceHistoryProvider, Depends(get_history_provider)],
        sell: Annotated[UsdRateProvider | None, Depends(get_ptax_provider)],
        buy: Annotated[UsdBuyRateProvider | None, Depends(get_ptax_buy_provider)],
    ) -> None:
        self.quotes, self.history = quotes, history
        self.rates = cases.Rates(sell, buy)


@router.get("")
def dollar_account(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    user_id: CurrentUserId,
    repo: Repo,
    gate: Annotated[ReportGate, Depends(get_dollar_account_gate)],
    reading: Annotated[_Reading, Depends()],
    providers: Annotated[_Providers, Depends()],
    today: Today,
    *,
    quotes: Annotated[bool, Query(description="Busca preços (envia só os tickers)")] = False,
) -> DollarAccountOut:
    sources = Sources(
        ledger=reading.ledger,
        assets=reading.assets,
        income=reading.income,
        prices=reading.prices,
        history=providers.history if quotes else None,
        quotes=providers.quotes if quotes else None,
    )
    try:
        with gate.slot(user_id):
            found = cases.load_account(
                repo, sources, reading.holdings, reading.tax, user_id, today, providers.rates
            )
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(
                status.HTTP_429_TOO_MANY_REQUESTS, "A conta já está sendo montada. Aguarde."
            ) from None
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Servidor ocupado. Tente de novo em instantes."
        ) from None
    except TooManyAssetsError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except (DomainError, ArithmeticError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Não foi possível montar a conta em dólar com os dados salvos.",
        ) from None
    outcome = found.outcome
    return DollarAccountOut(
        conversions=[_conversion_out(item) for item in found.conversions],
        balance_usd=cents(found.balance.usd),
        missing_usd=cents(found.balance.missing),
        invested_usd=cents(found.invested_usd),
        without_price=found.without_price,
        income_usd=cents(found.income_usd),
        withheld_brl=_maybe(found.withheld),
        tax_brl=_maybe(found.tax),
        rate=None if found.rate is None else _rate(found.rate),
        rate_date=found.rate_day,
        result=None
        if outcome is None
        else ResultOut(
            put_in=cents(outcome.put_in),
            worth=cents(outcome.worth),
            total=cents(outcome.total),
            asset=cents(outcome.asset),
            dollar=cents(outcome.dollar),
            costs=cents(outcome.costs),
        ),
        other_dollars=found.other_dollars,
        quotes_requested=quotes,
        points=[_point_out(point) for point in found.points],
    )


@router.post("/conversions", status_code=status.HTTP_201_CREATED)
def create(
    body: ConversionIn, user_id: CurrentUserId, repo: Repo, audit_repo: Audit, today: Today
) -> CreatedOut:
    with _errors():
        key = cases.add_conversion(
            repo, audit_repo, user_id, body.to_domain(), body.institution, today
        )
    return CreatedOut(id=key)


@router.put("/conversions/{conversion_id}", status_code=status.HTTP_204_NO_CONTENT)
def update(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    conversion_id: uuid.UUID,
    body: ConversionIn,
    user_id: CurrentUserId,
    repo: Repo,
    audit_repo: Audit,
    today: Today,
) -> Response:
    with _errors():
        cases.update_conversion(
            repo, audit_repo, user_id, conversion_id, body.to_domain(), body.institution, today
        )
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/conversions/{conversion_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(
    conversion_id: uuid.UUID, user_id: CurrentUserId, repo: Repo, audit_repo: Audit
) -> Response:
    with _errors():
        cases.delete_conversion(repo, audit_repo, user_id, conversion_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/conversions/{conversion_id}/entries")
def entries(conversion_id: uuid.UUID, fin: Fin, repo: Repo) -> list[TransactionOut]:
    with _errors():
        return [transaction_out(item) for item in cases.entries_for(fin, repo, conversion_id)]


@router.put("/conversions/{conversion_id}/entry", status_code=status.HTTP_204_NO_CONTENT)
def link(conversion_id: uuid.UUID, body: EntryIn, fin: Fin, repo: Repo) -> Response:
    with _errors():
        cases.link_entry(fin, repo, conversion_id, body.entry_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/conversions/{conversion_id}/entry", status_code=status.HTTP_204_NO_CONTENT)
def unlink(
    conversion_id: uuid.UUID, user_id: CurrentUserId, repo: Repo, audit_repo: Audit
) -> Response:
    with _errors():
        cases.unlink_entry(repo, audit_repo, user_id, conversion_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
