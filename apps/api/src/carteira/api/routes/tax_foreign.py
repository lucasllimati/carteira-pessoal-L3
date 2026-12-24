"""Imposto do exterior (Lei 14.754/2023): `GET /tax/foreign?year=AAAA`.

Apuração anual das ações, ETFs e REITs em dólar da **carteira principal**: cada venda e
cada provento em dólar e em reais, com a PTAX e o dia dela, a perda que vem de anos
anteriores, a base, os 15%, o imposto pago lá fora que deduz e o que sobra a pagar no
ajuste anual. Nada é guardado: tudo sai do ledger e da PTAX do Banco Central. `cost_gaps`
lista as vendas com o custo incompleto que mexem no ano (caso custos-002).

Como os outros relatórios do imposto: só do usuário da sessão, header anti-CSRF,
`Cache-Control: no-store` e `ReportGate`. Sem PTAX (desligada ou fora do ar), responde
200 com `unavailable` dizendo o motivo e sem totais.
"""

from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    IncomeRepository,
    LedgerRepository,
    TaxRepository,
)
from carteira.api.deps import (
    CurrentUserId,
    Today,
    assets,
    get_ptax_buy_provider,
    get_ptax_provider,
    main_income,
    main_ledger,
    require_web_client,
    tax,
)
from carteira.api.formatting import cents, money_out, plain
from carteira.api.report_gate import ReportGate, get_report_gate
from carteira.api.routes.tax import (
    DISCLAIMER,
    CostGapOut,
    SourceOut,
    _no_store,
    _report_slot,
    cost_gaps_out,
)
from carteira.application import foreign_tax as cases
from carteira.domain.errors import DomainError
from carteira.domain.market import UsdBuyRateProvider, UsdRateProvider
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.tax.foreign import (
    FIRST_YEAR,
    SOURCES,
    ForeignHolding,
    ForeignIncome,
    ForeignSale,
    ForeignYear,
)
from carteira.domain.tax.irpf import (
    FOREIGN_COUNTRY,
    code_for,
    codes_confirmed,
    foreign_description,
)

router = APIRouter(prefix="/tax", tags=["imposto de renda"])
Ledger = Annotated[LedgerRepository, Depends(main_ledger)]
Assets = Annotated[AssetRepository, Depends(assets)]
Tax = Annotated[TaxRepository, Depends(tax)]
Income = Annotated[IncomeRepository, Depends(main_income)]
Gate = Annotated[ReportGate, Depends(get_report_gate)]
Sell = Annotated[UsdRateProvider | None, Depends(get_ptax_provider)]
Buy = Annotated[UsdBuyRateProvider | None, Depends(get_ptax_buy_provider)]
_RATE = Decimal("0.0001")  # PTAX com 4 casas, como o Banco Central publica
NOTES = [
    "Custo convertido pela PTAX de venda do dia de cada compra e a venda pela do dia da "
    "venda (Lei 14.754/2023, art. 15).",
    "Imposto pago lá fora: convertido pela PTAX de compra do dia do pagamento e abatido até "
    "o que o provento acrescenta ao imposto daqui (art. 4º). Não abate se puder ser "
    "devolvido lá fora; confirme com um contador.",
    "Dia sem PTAX (fim de semana ou feriado): usamos a última publicada antes dele.",
    "Bens e Direitos: ações, ETFs e REITs do exterior no grupo 03, código 01, com o país e o "
    "custo em reais de cada compra pela PTAX de venda do dia (Lei 9.250/1995, art. 25). "
    "Para ETF e REIT, confira o código com um contador.",
]
NOTE_NO_GROSS = (
    "Há provento sem o imposto retido lá fora: o valor recebido conta como bruto e a base "
    "pode estar menor que a real. Em Proventos, informe o imposto retido."
)
# Dúvida 33: a lei diz a média, não a ordem dentro do dia (caso exterior-003).
NOTE_SAME_DAY = (
    "Há compra e venda do mesmo ativo no mesmo dia. A lei manda usar a média ponderada dos "
    "custos (Lei 7.713/1988, art. 16, § 2º), mas não diz a ordem dentro do dia: o app "
    "considera que a venda sai primeiro do que você já tinha. Confirme com um contador."
)


class ForeignSaleOut(BaseModel):
    date: str
    ticker: str
    quantity: str
    proceeds_usd: str
    proceeds_brl: str
    cost_usd: str
    cost_brl: str
    profit_usd: str
    profit_brl: str
    ptax: str
    ptax_date: str
    cost_pending: bool


class ForeignIncomeOut(BaseModel):
    date: str
    ticker: str
    kind: str
    gross_usd: str
    gross_brl: str
    withheld_usd: str
    withheld_brl: str
    withheld_known: bool
    ptax: str
    ptax_date: str
    ptax_buy: str | None
    ptax_buy_date: str | None
    credit: str


class ForeignTotalsOut(BaseModel):
    result_usd: str
    result_brl: str
    loss_before: str
    base: str
    loss_after: str
    tax_before_credit: str
    credit: str
    tax_due: str


class HoldingOut(BaseModel):
    ticker: str
    asset_class: str
    group: str | None  # None: tabela de códigos do ano ainda não conferida
    code: str | None
    code_label: str | None
    country: str
    quantity_before: str
    cost_before_usd: str
    cost_before_brl: str
    quantity: str
    cost_usd: str
    cost_brl: str
    description: str
    cost_pending: bool


class SkippedOut(BaseModel):
    ticker: str
    reason: str


class ForeignOut(BaseModel):
    disclaimer: str
    year: int
    years: list[int]
    rate_pct: str
    unavailable: str | None
    sources: list[SourceOut]
    notes: list[str]
    sales: list[ForeignSaleOut]
    income: list[ForeignIncomeOut]
    totals: ForeignTotalsOut | None
    holdings: list[HoldingOut]
    codes_confirmed: bool  # False: código da última tabela conferida, para conferir
    skipped: list[SkippedOut]
    cost_gaps: list[CostGapOut]


def _rate(value: Decimal) -> str:
    return str(value.quantize(_RATE))


def _sale_out(sale: ForeignSale) -> ForeignSaleOut:
    return ForeignSaleOut(
        date=sale.day.isoformat(),
        ticker=sale.ticker,
        quantity=plain(sale.quantity),
        proceeds_usd=money_out(sale.proceeds.usd),
        proceeds_brl=money_out(sale.proceeds.brl),
        cost_usd=money_out(sale.cost.usd),
        cost_brl=money_out(sale.cost.brl),
        profit_usd=money_out(sale.profit.usd),
        profit_brl=money_out(sale.profit.brl),
        ptax=_rate(sale.rate),
        ptax_date=sale.rate_day.isoformat(),
        cost_pending=sale.cost_pending,
    )


def _income_out(item: ForeignIncome) -> ForeignIncomeOut:
    return ForeignIncomeOut(
        date=item.day.isoformat(),
        ticker=item.ticker,
        kind=item.kind,
        gross_usd=money_out(item.gross.usd),
        gross_brl=money_out(item.gross.brl),
        withheld_usd=money_out(item.withheld.usd),
        withheld_brl=money_out(item.withheld.brl),
        withheld_known=item.withheld_known,
        ptax=_rate(item.rate),
        ptax_date=item.rate_day.isoformat(),
        ptax_buy=None if item.buy_rate is None else _rate(item.buy_rate),
        ptax_buy_date=None if item.buy_rate_day is None else item.buy_rate_day.isoformat(),
        credit=money_out(item.credit),
    )


def _holding_out(item: ForeignHolding, asset_class: AssetClass, year: int) -> HoldingOut:
    code = code_for(AssetClass.ACOES, year)  # 03.01 com o país (dúvida 10, caso exterior-002)
    return HoldingOut(
        ticker=item.ticker,
        asset_class=asset_class.value,
        group=None if code is None else code.group,
        code=None if code is None else code.code,
        code_label=None if code is None else code.label,
        country=FOREIGN_COUNTRY,
        quantity_before=plain(item.quantity_before),
        cost_before_usd=money_out(item.cost_before.usd),
        cost_before_brl=money_out(item.cost_before.brl),
        quantity=plain(item.quantity),
        cost_usd=money_out(item.cost.usd),
        cost_brl=money_out(item.cost.brl),
        description=foreign_description(
            asset_class,
            item.ticker,
            item.quantity,
            item.cost.usd.amount,
            item.cost.brl.amount,
            year,
        ),
        cost_pending=item.cost_pending,
    )


def _notes(year: ForeignYear | None, *, same_day: bool) -> list[str]:
    notes = list(NOTES)
    if year is not None and any(not item.withheld_known for item in year.income):
        notes.append(NOTE_NO_GROSS)
    if same_day:
        notes.append(NOTE_SAME_DAY)
    return notes


def _out(report: cases.ForeignReport) -> ForeignOut:
    year = report.computed
    return ForeignOut(
        disclaimer=DISCLAIMER,
        year=report.year,
        years=report.years,
        rate_pct=cents(cases.rate_pct(report.year)),
        unavailable=report.unavailable,
        sources=[SourceOut(citation=s.citation, url=s.url) for s in SOURCES],
        notes=_notes(year, same_day=report.same_day),
        sales=[] if year is None else [_sale_out(s) for s in year.sales],
        income=[] if year is None else [_income_out(i) for i in year.income],
        totals=None
        if year is None
        else ForeignTotalsOut(
            result_usd=money_out(year.result.usd),
            result_brl=money_out(year.result.brl),
            loss_before=money_out(year.loss_before),
            base=money_out(year.base),
            loss_after=money_out(year.loss_after),
            tax_before_credit=money_out(year.tax_before_credit),
            credit=money_out(year.credit),
            tax_due=money_out(year.tax_due),
        ),
        codes_confirmed=codes_confirmed(report.year),
        holdings=[_holding_out(h, report.classes[h.ticker], report.year) for h in report.holdings],
        skipped=[SkippedOut(ticker=s.ticker, reason=s.reason) for s in report.skipped],
        cost_gaps=cost_gaps_out(report.gaps),
    )


@router.get("/foreign", dependencies=[Depends(require_web_client)])
def foreign(  # noqa: PLR0917 - repositórios, cotações e cabeçalhos do relatório
    user_id: CurrentUserId,
    repo: Ledger,
    asset_repo: Assets,
    income_repo: Income,
    tax_repo: Tax,
    today: Today,
    gate: Gate,
    sell: Sell,
    buy: Buy,
    response: Response,
    year: Annotated[int | None, Query(ge=FIRST_YEAR, description="Ano-calendário")] = None,
) -> ForeignOut:
    _no_store(response)
    chosen = year if year is not None else max(today.year - 1, FIRST_YEAR)
    if chosen > today.year:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Esse ano ainda não começou.")
    try:
        with _report_slot(gate, user_id):
            report = cases.foreign_tax_report(
                repo, asset_repo, income_repo, tax_repo, user_id, chosen, today, sell, buy
            )
    except (ArithmeticError, DomainError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Valores fora do intervalo aceito."
        ) from None
    return _out(report)
