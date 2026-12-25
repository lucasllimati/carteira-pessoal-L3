"""Imposto de renda: apuração mensal de renda variável (DARF) e prejuízo inicial.

- `GET /tax/monthly`: meses com venda, recalculados do ledger (nada de imposto é
  guardado), com o termômetro dos R$ 20 mil, o prejuízo por grupo, o IRRF estimado e
  o DARF; e as vendas que ficam fora da apuração mensal, com o motivo. `cost_gaps` lista
  as vendas com o custo incompleto (caso custos-002), e `uncertain` marca os meses em que o
  imposto pode mudar por causa delas. O IRPF e o exterior trazem a mesma lista.
- `PUT /tax/opening-losses`: prejuízo a compensar de antes do primeiro lançamento
  (operações comuns e FII). Mutação: exige o header anti-CSRF.
- `PUT /tax/darf/{AAAA-MM}` e `DELETE /tax/darf/{AAAA-MM}`: o DARF pago informado pela
  pessoa (data e valores da guia; nada calculado). O mensal traz a situação de cada mês
  (`status`), o pagamento, o `today` da API e os pagamentos de meses fora do relatório.
- `GET /tax/irpf?year=AAAA`: o que vai para a declaração do ano (padrão: o ano
  anterior). Bens e Direitos de bolsa pelo custo em 31/12, rendimentos por ativo e a
  renda variável do ano; exterior e investimentos pelo valor ficam para conferir.
- `POST /tax/simulate-sale`: "e se eu vender?", o resultado e o efeito no imposto do mês
  de uma venda com a data de hoje. Não grava nada. É a única rota daqui que segue a
  carteira em uso: fora da principal, vem só o resultado, com o motivo.
- `POST /tax/loss-use`: prejuízo que pode ser usado, uma simulação dessas por posição da
  carteira principal que está no negativo, com as cotações que a tela já tem.

Sempre do usuário da sessão. Valores em string decimal; toda resposta traz o aviso.
Os GETs também exigem o header anti-CSRF (são caros: reproduzem o ledger inteiro), saem
com `Cache-Control: no-store` (a declaração não fica no cache do navegador) e passam
pelo `ReportGate`: um relatório por pessoa e poucos no processo (429/503 na hora).
"""

import uuid
from collections.abc import Iterable, Iterator, Mapping
from contextlib import contextmanager
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, ConfigDict, Field

from carteira.adapters.persistence.repositories import (
    AssetProfileRepository,
    AssetRepository,
    AuditRepository,
    HoldingRepository,
    IncomeRepository,
    LedgerRepository,
    LendingRepository,
    TaxRepository,
)
from carteira.api.deps import (
    CurrentPortfolio,
    CurrentUserId,
    MainPortfolio,
    Today,
    asset_profiles,
    assets,
    audit,
    ledger,
    main_holdings,
    main_income,
    main_ledger,
    main_lending,
    require_web_client,
    tax,
)
from carteira.api.formatting import cents, money_out, plain
from carteira.api.report_gate import ReportBusyError, ReportGate, get_report_gate
from carteira.application import darf_payments as darf_cases
from carteira.application import irpf as irpf_cases
from carteira.application import loss_use as loss_cases
from carteira.application import sale_simulation as sale_cases
from carteira.application import tax as tax_cases
from carteira.application.high_income import HighIncome
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.lending import YearTotal
from carteira.domain.money import Currency, Money
from carteira.domain.tax import irpf as codes
from carteira.domain.tax.monthly import MonthTax, PoolMonth
from carteira.domain.tax.rules import (
    STOCK_EXEMPTION_LIMIT,
    TaxPool,
    Versioned,
    in_force,
    sources_in_force,
)

router = APIRouter(prefix="/tax", tags=["imposto de renda"])
Ledger = Annotated[LedgerRepository, Depends(main_ledger)]
ActiveLedger = Annotated[LedgerRepository, Depends(ledger)]
Assets = Annotated[AssetRepository, Depends(assets)]
Tax = Annotated[TaxRepository, Depends(tax)]
Audit = Annotated[AuditRepository, Depends(audit)]
Income = Annotated[IncomeRepository, Depends(main_income)]
Holdings = Annotated[HoldingRepository, Depends(main_holdings)]
Lending = Annotated[LendingRepository, Depends(main_lending)]
Gate = Annotated[ReportGate, Depends(get_report_gate)]
Profiles = Annotated[AssetProfileRepository, Depends(asset_profiles)]
DISCLAIMER = "Confira com um contador; regras podem mudar."
_HUNDRED = Decimal(100)
MAX_LOSS_PRICES = 60  # cada posição no negativo refaz a apuração


class PoolOut(BaseModel):
    pool: str
    result: str
    exempt_gain: str
    loss_before: str
    loss_used: str
    loss_after: str
    taxable: str
    rate_pct: str
    tax: str


class SaleOut(BaseModel):
    trade_date: date
    ticker: str
    kind: str
    gross: str
    profit: str
    settlement_date: bool
    cost_pending: bool
    day_trade: bool


class PaymentOut(BaseModel):
    """O DARF pago, como a pessoa informou (valores da guia; nada calculado aqui)."""

    paid_on: date
    principal: str
    fine: str
    interest: str
    total: str


class MonthOut(BaseModel):
    month: str
    stock_sales: str
    stock_exemption_limit: str
    stock_exempt: bool
    pools: list[PoolOut]
    tax_due: str
    withholding: str
    withholding_noted: str
    withholding_day_trade: str
    withholding_source: Literal["notes", "estimated", "mixed"]
    withholding_used: str
    withholding_left: str
    carried_in: str
    darf: str
    carried_out: str
    darf_code: str
    due_date: date | None
    estimated: bool
    cost_pending: bool
    # O imposto pode mudar quando o custo que falta entrar (neste mês ou num anterior).
    uncertain: bool
    # Grupos cujo prejuízo a compensar, no fim do mês, pode mudar pelo mesmo motivo.
    doubtful_losses: list[str]
    units_exempt: bool
    day_trade: bool
    sales: list[SaleOut]
    # Só no mensal (o IRPF não traz): situação do DARF (nothing_due, due, overdue, paid
    # ou paid_partial) e o pagamento informado.
    status: str | None = None
    payment: PaymentOut | None = None


class OutsideOut(BaseModel):
    trade_date: date
    ticker: str
    asset_class: str
    currency: str
    profit: str
    reason: str
    day_trade: bool
    cost_pending: bool


class CostGapOut(BaseModel):
    """Venda com o custo incompleto: `shortfall` = passou do que havia em carteira (falta
    uma compra); `cost` = há ação recebida ou direito comprado sem o custo informado."""

    ticker: str
    trade_date: date
    kind: Literal["shortfall", "cost"]


class LossesOut(BaseModel):
    comum: str
    fii: str
    # Prejuízo de day trade: só o dos meses (o inicial informado ainda não tem campo).
    day_trade: str = "0.00"


class LossesSavedOut(LossesOut):
    disclaimer: str


class SourceOut(BaseModel):
    citation: str
    url: str


class PaymentOutsideOut(BaseModel):
    """Pagamento informado de um mês que não está no relatório (sem venda, ou que saiu
    dele): fica visível para a pessoa conferir ou desfazer."""

    month: str
    payment: PaymentOut


class MonthlyTaxOut(BaseModel):
    disclaimer: str
    # Hoje para a API (fuso do app): a web usa no limite da data do pagamento.
    today: date
    # Limite de isenção das ações vigente hoje (termômetro do mês corrente).
    stock_exemption_limit_now: str
    sources: list[SourceOut]
    opening_losses: LossesOut
    months: list[MonthOut]
    outside: list[OutsideOut]
    payments_outside: list[PaymentOutsideOut]
    cost_gaps: list[CostGapOut]


class LossesIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    comum: Decimal = Field(ge=0, max_digits=15, decimal_places=2)
    fii: Decimal = Field(ge=0, max_digits=15, decimal_places=2)


def _pool_out(pool: TaxPool, item: PoolMonth) -> PoolOut:
    return PoolOut(
        pool=pool.value,
        result=money_out(item.result),
        exempt_gain=money_out(item.exempt_gain),
        loss_before=money_out(item.loss_before),
        loss_used=money_out(item.loss_used),
        loss_after=money_out(item.loss_after),
        taxable=money_out(item.taxable),
        rate_pct=plain(item.rate * _HUNDRED),
        tax=money_out(item.tax),
    )


def cost_gaps_out(gaps: Iterable[tax_cases.CostGap]) -> list[CostGapOut]:
    return [
        CostGapOut(
            ticker=gap.ticker, trade_date=gap.day, kind="shortfall" if gap.shortfall else "cost"
        )
        for gap in gaps
    ]


def _payment_out(payment: darf_cases.DarfPayment) -> PaymentOut:
    return PaymentOut(
        paid_on=payment.paid_on,
        principal=money_out(Money(payment.principal, Currency.BRL)),
        fine=money_out(Money(payment.fine, Currency.BRL)),
        interest=money_out(Money(payment.interest, Currency.BRL)),
        total=money_out(Money(payment.total, Currency.BRL)),
    )


def _month_out(
    item: MonthTax, payment: darf_cases.DarfPayment | None = None, today: date | None = None
) -> MonthOut:
    status = (
        None
        if today is None
        else darf_cases.darf_status(item.darf.amount, item.due_date, payment, today).value
    )
    return MonthOut(
        month=str(item.month),
        stock_sales=money_out(item.stock_sales),
        stock_exemption_limit=money_out(item.stock_exemption_limit),
        stock_exempt=item.stock_exempt,
        pools=[_pool_out(pool, item.pools[pool]) for pool in TaxPool],
        tax_due=money_out(item.tax_due),
        withholding=money_out(item.withholding),
        withholding_noted=money_out(item.withholding_noted),
        withholding_day_trade=money_out(item.withholding_day_trade),
        withholding_source=item.withholding_source.value,
        withholding_used=money_out(item.withholding_used),
        withholding_left=money_out(item.withholding_left),
        carried_in=money_out(item.carried_in),
        darf=money_out(item.darf),
        carried_out=money_out(item.carried_out),
        darf_code=item.darf_code,
        due_date=item.due_date,
        estimated=item.estimated,
        cost_pending=item.cost_pending,
        uncertain=item.uncertain,
        doubtful_losses=_pools_out(item.doubtful_losses),
        units_exempt=item.units_exempt,
        day_trade=item.day_trade,
        sales=[
            SaleOut(
                trade_date=s.day,
                ticker=s.ticker,
                kind=s.kind.value,
                gross=money_out(s.gross),
                profit=money_out(s.profit),
                settlement_date=s.settlement_date,
                cost_pending=s.cost_pending,
                day_trade=s.day_trade,
            )
            for s in item.sales
        ],
        status=status,
        payment=_payment_out(payment) if payment is not None else None,
    )


def _pools_out(pools: Iterable[TaxPool]) -> list[str]:
    return sorted(pool.value for pool in pools)


def _losses_out(losses: Mapping[TaxPool, Money]) -> LossesOut:
    return LossesOut(
        comum=money_out(losses[TaxPool.COMMON]),
        fii=money_out(losses[TaxPool.FII]),
        day_trade=money_out(losses[TaxPool.DAY_TRADE]),
    )


_BUSY_PERSON = "O cálculo do imposto ainda está rodando. Tente de novo em instantes."
_BUSY_SERVER = "Muitos cálculos ao mesmo tempo. Tente de novo em instantes."


@contextmanager
def _report_slot(gate: ReportGate, user_id: uuid.UUID) -> Iterator[None]:
    try:
        with gate.slot(user_id):
            yield
    except ReportBusyError as busy:
        if busy.per_user:
            raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, _BUSY_PERSON) from None
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, _BUSY_SERVER) from None


def _no_store(response: Response) -> None:
    response.headers["Cache-Control"] = "no-store"


@router.get("/monthly", dependencies=[Depends(require_web_client)])
def monthly(  # noqa: PLR0917 - repositórios, limite e cabeçalhos do relatório
    user_id: CurrentUserId,
    repo: Ledger,
    asset_repo: Assets,
    tax_repo: Tax,
    today: Today,
    gate: Gate,
    response: Response,
) -> MonthlyTaxOut:
    _no_store(response)
    try:
        with _report_slot(gate, user_id):
            report = tax_cases.tax_report(repo, asset_repo, tax_repo, user_id)
            payments = darf_cases.payments_by_month(tax_repo, user_id)
    except (ArithmeticError, DomainError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Valores fora do intervalo aceito."
        ) from None
    return MonthlyTaxOut(
        disclaimer=DISCLAIMER,
        today=today,
        stock_exemption_limit_now=cents(in_force(STOCK_EXEMPTION_LIMIT, today)),
        sources=[SourceOut(citation=s.citation, url=s.url) for s in sources_in_force(today)],
        opening_losses=_losses_out(report.opening_losses),
        months=[_month_out(m, payments.get(m.month), today) for m in report.months],
        outside=[
            OutsideOut(
                trade_date=o.day,
                ticker=o.ticker,
                asset_class=o.asset_class.value,
                currency=o.currency.value,
                profit=money_out(o.profit),
                reason=o.reason,
                day_trade=o.day_trade,
                cost_pending=o.cost_pending,
            )
            for o in report.outside
        ],
        cost_gaps=cost_gaps_out(report.gaps),
        payments_outside=[
            PaymentOutsideOut(month=str(month), payment=_payment_out(payment))
            for month, payment in sorted(payments.items())
            if month not in {m.month for m in report.months}
        ],
    )


class SaleSimulationIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str = Field(min_length=1, max_length=12)
    quantity: Decimal = Field(gt=0, max_digits=28, decimal_places=10)
    unit_price: Decimal = Field(gt=0, max_digits=20, decimal_places=8)
    fees: Decimal = Field(default=Decimal(0), ge=0, max_digits=20, decimal_places=2)
    currency: Literal["BRL", "USD"] = "BRL"

    def to_trade(self, today: date) -> Trade:
        currency = Currency(self.currency)
        return Trade(
            trade_date=today,
            ticker=self.ticker,
            side=TradeSide.SELL,
            quantity=self.quantity,
            unit_price=Money(self.unit_price, currency),
            fees=Money(self.fees, currency),
        )


class LossChangeOut(BaseModel):
    pool: str
    change: str  # positivo: sobra mais prejuízo a compensar; negativo: a venda usa


class SaleTaxOut(BaseModel):
    """Efeito da venda no imposto do mês (o mês com ela menos o mês sem ela)."""

    month: str
    extra_tax: str  # negativo: o prejuízo da venda abate o imposto do mês
    net_after_tax: str
    loss_changes: list[LossChangeOut]
    is_stock: bool
    stock_sales_before: str
    stock_sales_after: str
    stock_exemption_limit: str
    stock_exempt: bool
    exempt: bool  # há lucro isento de ações no mês, com a venda
    loses_exemption: bool  # havia lucro isento no mês, e deixa de ser
    unit_exempt: bool
    estimated: bool
    uncertain: bool  # o mês depende de uma venda com o custo incompleto
    partial: bool  # uma parte da venda ficou fora da conta (motivo em `tax_note`)
    darf: str  # o DARF do mês inteiro, com a venda
    carried_out: str  # abaixo do mínimo: soma ao mês seguinte
    due_date: date | None


class SaleSimulationOut(BaseModel):
    ticker: str
    currency: str
    trade_date: date
    quantity: str
    quantity_left: str
    gross: str
    proceeds: str
    cost_basis: str
    profit: str
    day_trade: bool
    cost_pending: bool
    tax: SaleTaxOut | None
    tax_note: str | None
    disclaimer: str


def _sale_tax_out(result: sale_cases.SaleSimulation) -> SaleTaxOut | None:
    tax_effect, net = result.tax, result.net_after_tax
    if tax_effect is None or net is None:
        return None
    month = tax_effect.after
    return SaleTaxOut(
        month=str(month.month),
        extra_tax=money_out(tax_effect.extra_tax),
        net_after_tax=money_out(net),
        loss_changes=[
            LossChangeOut(pool=pool.value, change=money_out(change))
            for pool, change in tax_effect.loss_changes.items()
        ],
        is_stock=tax_effect.is_stock,
        stock_sales_before=money_out(tax_effect.stock_sales_before),
        stock_sales_after=money_out(month.stock_sales),
        stock_exemption_limit=money_out(month.stock_exemption_limit),
        stock_exempt=month.stock_exempt,
        exempt=tax_effect.exempt,
        loses_exemption=tax_effect.loses_exemption,
        unit_exempt=tax_effect.unit_exempt,
        estimated=tax_effect.estimated,
        uncertain=month.uncertain,
        partial=result.tax_note is not None,
        darf=money_out(month.darf),
        carried_out=money_out(month.carried_out),
        due_date=month.due_date,
    )


@router.post("/simulate-sale", dependencies=[Depends(require_web_client)])
def simulate_sale(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: SaleSimulationIn,
    user_id: CurrentUserId,
    portfolio_id: CurrentPortfolio,
    main_id: MainPortfolio,
    repo: ActiveLedger,
    asset_repo: Assets,
    tax_repo: Tax,
    today: Today,
    gate: Gate,
    response: Response,
) -> SaleSimulationOut:
    """Resultado e imposto de uma venda hipotética, com a data de hoje. Não grava nada."""
    _no_store(response)
    try:
        sale = body.to_trade(today)
        with _report_slot(gate, user_id):
            data = tax_cases.load_tax_data(
                repo, asset_repo, tax_repo, user_id, [(sale.ticker, sale.unit_price.currency)]
            )
            result = sale_cases.simulate_sale(data, sale, main=portfolio_id == main_id)
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except ArithmeticError:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Valores fora do intervalo aceito."
        ) from None
    return SaleSimulationOut(
        ticker=sale.ticker,
        currency=sale.unit_price.currency.value,
        trade_date=today,
        quantity=plain(sale.quantity),
        quantity_left=plain(result.quantity_left),
        gross=money_out(sale.gross_value),
        proceeds=money_out(result.proceeds),
        cost_basis=money_out(result.cost_basis),
        profit=money_out(result.profit),
        day_trade=result.day_trade,
        cost_pending=result.cost_pending,
        tax=_sale_tax_out(result),
        tax_note=result.tax_note,
        disclaimer=DISCLAIMER,
    )


class PriceIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    ticker: str = Field(min_length=1, max_length=12)
    unit_price: Decimal = Field(gt=0, max_digits=20, decimal_places=8)


class LossUseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    prices: list[PriceIn] = Field(min_length=1, max_length=MAX_LOSS_PRICES)


class LossUseItemOut(BaseModel):
    ticker: str
    pool: str
    loss: str  # sem sinal
    cost_pending: bool
    tax: SaleTaxOut


class LossUseOut(BaseModel):
    items: list[LossUseItemOut]
    disclaimer: str


@router.post("/loss-use", dependencies=[Depends(require_web_client)])
def loss_use(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    body: LossUseIn,
    user_id: CurrentUserId,
    repo: Ledger,
    asset_repo: Assets,
    tax_repo: Tax,
    today: Today,
    gate: Gate,
    response: Response,
) -> LossUseOut:
    """O efeito no imposto de cada posição no negativo, se vendida hoje. Não grava nada."""
    _no_store(response)
    prices = {
        item.ticker.strip().upper(): Money(item.unit_price, Currency.BRL) for item in body.prices
    }
    try:
        with _report_slot(gate, user_id):
            data = tax_cases.load_tax_data(repo, asset_repo, tax_repo, user_id)
            found = loss_cases.losing_positions(data, prices, today)
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except ArithmeticError:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Valores fora do intervalo aceito."
        ) from None
    items = []
    for result in found:
        effect = _sale_tax_out(result)
        if effect is None:
            continue
        items.append(
            LossUseItemOut(
                ticker=result.trade.ticker,
                pool=loss_cases.pool_of(data, result.trade.ticker).value,
                loss=money_out(Money.zero(Currency.BRL) - result.profit),
                cost_pending=result.cost_pending,
                tax=effect,
            )
        )
    return LossUseOut(items=items, disclaimer=DISCLAIMER)


class DarfPaymentIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    paid_on: date
    principal: Decimal = Field(gt=0, max_digits=15, decimal_places=2)
    fine: Decimal = Field(default=Decimal(0), ge=0, max_digits=15, decimal_places=2)
    interest: Decimal = Field(default=Decimal(0), ge=0, max_digits=15, decimal_places=2)


def _month_of(text: str) -> YearMonth:
    try:
        return YearMonth.parse(text)
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None


@router.put("/darf/{month}", dependencies=[Depends(require_web_client)])
def pay_darf(  # noqa: PLR0917 - parâmetros injetados pelo FastAPI
    month: str,
    body: DarfPaymentIn,
    user_id: CurrentUserId,
    tax_repo: Tax,
    audit_repo: Audit,
    today: Today,
    response: Response,
) -> PaymentOut:
    """Marca o DARF do mês de apuração como pago (data e valores da guia)."""
    _no_store(response)
    period = _month_of(month)
    try:
        payment = darf_cases.record_payment(
            tax_repo,
            user_id,
            period,
            paid_on=body.paid_on,
            principal=body.principal,
            fine=body.fine,
            interest=body.interest,
            today=today,
        )
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    audit_repo.record(user_id, "tax.darf_paid", f"DARF de {period} marcado como pago")
    return _payment_out(payment)


@router.delete(
    "/darf/{month}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_web_client)],
)
def unpay_darf(month: str, user_id: CurrentUserId, tax_repo: Tax, audit_repo: Audit) -> None:
    period = _month_of(month)
    try:
        darf_cases.remove_payment(tax_repo, user_id, period)
    except darf_cases.DarfPaymentNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    audit_repo.record(user_id, "tax.darf_unpaid", f"Pagamento do DARF de {period} desfeito")


@router.put("/opening-losses", dependencies=[Depends(require_web_client)])
def update_opening_losses(
    body: LossesIn, user_id: CurrentUserId, tax_repo: Tax, audit_repo: Audit
) -> LossesSavedOut:
    try:
        tax_cases.set_opening_losses(
            tax_repo, user_id, {TaxPool.COMMON: body.comum, TaxPool.FII: body.fii}
        )
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    audit_repo.record(user_id, "tax.opening_losses", "Prejuízo a compensar inicial atualizado")
    saved = _losses_out(tax_cases.opening_losses(tax_repo, user_id))
    return LossesSavedOut(comum=saved.comum, fii=saved.fii, disclaimer=DISCLAIMER)


class YearRowOut(BaseModel):
    year: int
    quantity: str
    cost: str
    income: str  # proventos recebidos no ano (reais, sem os estimados)


class AssetIncomeOut(BaseModel):
    """Provento do ativo no ano, já no código da ficha (o mesmo do cartão Rendimentos)."""

    sheet: str | None
    code: str | None
    label: str | None
    amount: str


class AssetLineOut(BaseModel):
    ticker: str
    asset_class: str
    code: str | None
    code_label: str | None
    quantity_before: str
    cost_before: str
    quantity: str
    cost: str
    description: str
    cost_pending: bool
    estimated: bool
    note: str | None
    # Ficha do IRPF: do cadastro do ativo (vazio = preencher em Cadastro).
    cnpj: str | None = None
    legal_name: str | None = None
    administrator: str | None = None
    income: list[AssetIncomeOut] = []
    history: list[YearRowOut] = []


class PendingAssetOut(BaseModel):
    name: str
    asset_class: str
    currency: str
    code_hint: str | None
    reason: str
    quantity: str | None
    cost: str | None
    invested_before: str | None  # valor aplicado em 31/12 (renda fixa e Tesouro, dúvida 11)
    invested: str | None
    receivable: str | None  # JCP a receber em 31/12 (dúvida 30)
    cost_pending: bool  # falta uma compra ou um custo


class IncomeItemOut(BaseModel):
    ticker: str
    amount: str


class IncomeGroupOut(BaseModel):
    sheet: str | None  # "isentos" ou "exclusivos"
    code: str | None
    label: str | None
    items: list[IncomeItemOut]
    total: str


class ExemptGainOut(BaseModel):
    sheet: str | None
    code: str | None
    label: str | None
    amount: str
    uncertain: bool  # alguma venda de ação de um mês isento está sem todo o custo


class IncomeOut(BaseModel):
    dividends: IncomeGroupOut
    fii_income: IncomeGroupOut
    jcp: IncomeGroupOut
    bonus: IncomeGroupOut
    exempt_stock_gains: ExemptGainOut


class OtherIncomeOut(BaseModel):
    ticker: str
    kind: str
    currency: str
    amount: str
    reason: str


class JcpMovedOut(BaseModel):
    """JCP creditado (aprovação da B3) num ano e pago no outro: entra no ano do crédito."""

    ticker: str
    pay_date: str
    credit_date: str
    amount: str


class DividendWithholdingOut(BaseModel):
    """Mês em que a mesma empresa pagou mais de R$ 50 mil de dividendos (Lei 15.270/2025)."""

    payer: str
    month: str
    total: str
    withholding: str


class MinimumTaxOut(BaseModel):
    """Parte da carteira na base do IRPFM, já acima do limite (Lei 15.270/2025)."""

    base: str
    threshold: str
    rate: str  # em %, como "5.00"


class HighIncomeOut(BaseModel):
    withholding: list[DividendWithholdingOut]
    minimum_tax: MinimumTaxOut | None


class LendingIncomeOut(BaseModel):
    """Remuneração do aluguel de ações de quem emprestou, no ano (dúvida 23)."""

    settlements: int  # liquidações (um contrato pode liquidar mais de uma vez)
    gross: str
    withheld: str
    net: str  # "Valor líquido" das notas (depois do IRRF e das taxas): o que vai na ficha
    reason: str


class IrpfOut(BaseModel):
    disclaimer: str
    year: int
    years: list[int]
    codes_confirmed: bool
    sources: list[SourceOut]
    assets: list[AssetLineOut]
    pending: list[PendingAssetOut]
    income: IncomeOut
    other_income: list[OtherIncomeOut]
    months: list[MonthOut]
    losses_end: LossesOut
    doubtful_losses: list[str]  # grupos em que esse prejuízo ainda pode mudar
    withholding_left_end: str
    jcp_moved: list[JcpMovedOut]
    high_income: HighIncomeOut
    lending: LendingIncomeOut | None = None
    cost_gaps: list[CostGapOut]


# Dúvida 23 (decidida em 21/12/2026, o dono delegou; caso aluguel-001): a ficha vem da B3,
# que retém o imposto; as fontes conferidas não dão o código, por isso nenhum é sugerido.
LENDING_REASON = (
    "Ficha Rendimentos Sujeitos à Tributação Exclusiva/Definitiva, como rendimento de "
    "aplicação financeira, com o valor líquido (o imposto já foi retido na fonte e é "
    "definitivo). Fonte pagadora e código: confira no informe de rendimentos da B3 ou da "
    "corretora. As ações emprestadas continuam suas em Bens e Direitos."
)


def _lending_out(total: YearTotal | None) -> LendingIncomeOut | None:
    if total is None:
        return None
    return LendingIncomeOut(
        settlements=total.count,
        gross=cents(total.gross),
        withheld=cents(total.withheld),
        net=cents(total.net),
        reason=LENDING_REASON,
    )


def _high_income_out(item: HighIncome) -> HighIncomeOut:
    tax = item.minimum_tax
    return HighIncomeOut(
        withholding=[
            DividendWithholdingOut(
                payer=w.payer,
                month=w.month.isoformat(),
                total=f"{w.total:.2f}",
                withholding=f"{w.withholding:.2f}",
            )
            for w in item.withholding
        ],
        minimum_tax=MinimumTaxOut(
            base=f"{tax.base:.2f}", threshold=f"{tax.threshold:.2f}", rate=f"{tax.rate * 100:.2f}"
        )
        if tax
        else None,
    )


def _group(
    versions: tuple[Versioned[codes.DeclarationCode], ...],
    lines: list[irpf_cases.IncomeLine],
    year: int,
) -> IncomeGroupOut:
    code = codes.declaration_code(versions, year)
    total = Money.zero(Currency.BRL)
    for line in lines:
        total += line.amount
    return IncomeGroupOut(
        sheet=code.group if code else None,
        code=code.code if code else None,
        label=code.label if code else None,
        items=[IncomeItemOut(ticker=i.ticker, amount=money_out(i.amount)) for i in lines],
        total=money_out(total),
    )


def _asset_income(report: irpf_cases.IrpfReport, ticker: str) -> list[AssetIncomeOut]:
    groups = (
        (codes.DIVIDENDS, report.dividends),
        (codes.FII_INCOME, report.fii_income),
        (codes.JCP, report.jcp),
        (codes.BONUS_SHARES, report.bonus),
    )
    found = []
    for versions, lines in groups:
        for line in lines:
            if line.ticker == ticker:
                code = codes.declaration_code(versions, report.year)
                found.append(
                    AssetIncomeOut(
                        sheet=code.group if code else None,
                        code=code.code if code else None,
                        label=code.label if code else None,
                        amount=money_out(line.amount),
                    )
                )
    return found


def _asset_out(item: irpf_cases.AssetLine, report: irpf_cases.IrpfReport) -> AssetLineOut:
    return AssetLineOut(
        ticker=item.ticker,
        asset_class=item.asset_class.value,
        code=str(item.code) if item.code else None,
        code_label=item.code.label if item.code else None,
        quantity_before=plain(item.quantity_before),
        cost_before=money_out(item.cost_before),
        quantity=plain(item.quantity),
        cost=money_out(item.cost),
        description=item.description,
        cost_pending=item.cost_pending,
        estimated=item.estimated,
        note=item.note,
        cnpj=item.cnpj,
        legal_name=item.legal_name,
        administrator=item.administrator,
        income=_asset_income(report, item.ticker),
        history=[
            YearRowOut(
                year=row.year,
                quantity=plain(row.quantity),
                cost=money_out(row.cost),
                income=money_out(row.income),
            )
            for row in item.history
        ],
    )


def _pending_out(item: irpf_cases.PendingAsset) -> PendingAssetOut:
    return PendingAssetOut(
        name=item.name,
        asset_class=item.asset_class.value,
        currency=item.currency.value,
        code_hint=item.code_hint,
        reason=item.reason,
        quantity=None if item.quantity is None else plain(item.quantity),
        cost=None if item.cost is None else money_out(item.cost),
        invested_before=None if item.invested_before is None else money_out(item.invested_before),
        invested=None if item.invested is None else money_out(item.invested),
        receivable=None if item.receivable is None else money_out(item.receivable),
        cost_pending=item.cost_pending,
    )


def _irpf_out(report: irpf_cases.IrpfReport) -> IrpfOut:
    year = report.year
    exempt = codes.declaration_code(codes.EXEMPT_STOCK_GAINS, year)
    return IrpfOut(
        disclaimer=DISCLAIMER,
        year=year,
        years=report.years,
        codes_confirmed=report.codes_confirmed,
        sources=[
            SourceOut(citation=s.citation, url=s.url)
            for s in (codes.AJUDA_2026, codes.COST_RULE, codes.JCP_CREDIT_SOURCE)
        ],
        assets=[_asset_out(a, report) for a in report.assets],
        pending=[_pending_out(p) for p in report.pending],
        income=IncomeOut(
            dividends=_group(codes.DIVIDENDS, report.dividends, year),
            fii_income=_group(codes.FII_INCOME, report.fii_income, year),
            jcp=_group(codes.JCP, report.jcp, year),
            bonus=_group(codes.BONUS_SHARES, report.bonus, year),
            exempt_stock_gains=ExemptGainOut(
                sheet=exempt.group if exempt else None,
                code=exempt.code if exempt else None,
                label=exempt.label if exempt else None,
                amount=money_out(report.exempt_stock_gains),
                uncertain=report.exempt_uncertain,
            ),
        ),
        other_income=[
            OtherIncomeOut(
                ticker=o.ticker,
                kind=o.kind.value,
                currency=o.amount.currency.value,
                amount=money_out(o.amount),
                reason=o.reason,
            )
            for o in report.other_income
        ],
        months=[_month_out(m) for m in report.months],
        losses_end=_losses_out(report.losses_end),
        doubtful_losses=_pools_out(report.doubtful_losses),
        withholding_left_end=money_out(report.withholding_left_end),
        jcp_moved=[
            JcpMovedOut(
                ticker=item.ticker,
                pay_date=item.pay_date.isoformat(),
                credit_date=item.credit_date.isoformat(),
                amount=money_out(item.amount),
            )
            for item in report.jcp_moved
        ],
        high_income=_high_income_out(report.high_income),
        lending=_lending_out(report.lending),
        cost_gaps=cost_gaps_out(report.gaps),
    )


@router.get("/irpf", dependencies=[Depends(require_web_client)])
def irpf(  # noqa: PLR0917 - os repositórios de tudo que vai para a declaração
    user_id: CurrentUserId,
    repo: Ledger,
    asset_repo: Assets,
    income_repo: Income,
    holding_repo: Holdings,
    tax_repo: Tax,
    profile_repo: Profiles,
    lending_repo: Lending,
    today: Today,
    gate: Gate,
    response: Response,
    year: Annotated[
        int | None, Query(ge=irpf_cases.FIRST_DECLARATION_YEAR, description="Ano-calendário")
    ] = None,
) -> IrpfOut:
    _no_store(response)
    chosen = year if year is not None else today.year - 1
    if chosen > today.year:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Esse ano ainda não começou.")
    try:
        with _report_slot(gate, user_id):
            report = irpf_cases.irpf_report(
                repo,
                asset_repo,
                income_repo,
                holding_repo,
                tax_repo,
                profile_repo,
                user_id,
                chosen,
                today,
                lending=lending_repo,
            )
    except (ArithmeticError, DomainError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Valores fora do intervalo aceito."
        ) from None
    return _irpf_out(report)
