"""Prévia da carteira a partir de um arquivo (sem persistência).

Só é registrada fora de staging/prod (ver `create_app`): ainda não há login, e o
arquivo é processado em memória e descartado. Nada do conteúdo é logado.

Cotações são opcionais (`?quotes=true`): só então os tickers são enviados ao
provedor de mercado (opt-in exigido para dados que saem da máquina).
"""

from collections.abc import Mapping, Sequence
from datetime import date, datetime
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from functools import lru_cache
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    HTTPException,
    Query,
    Response,
    UploadFile,
    status,
)
from pydantic import BaseModel

from carteira.adapters.connectors.template_csv.parser import TEMPLATE_HEADER
from carteira.adapters.market_data.b3_index import IndexHistoryProvider
from carteira.adapters.market_data.yahoo import YahooQuoteProvider
from carteira.api.custom_class_out import (
    CustomClassOut,
    CustomClassRef,
    custom_out,
    custom_ref,
)
from carteira.api.deps import require_web_client
from carteira.api.routes.holdings import HoldingOut, holding_out
from carteira.application.allocation import (
    ClassSlice,
    ClassValue,
    Targets,
    class_breakdown,
    resolve_keys,
)
from carteira.application.asset_settings import TickerTargets
from carteira.application.holdings import HoldingView, outside_reserve
from carteira.application.portfolio_preview import (
    PortfolioPreview,
    UnsupportedFileTypeError,
    preview_portfolio,
)
from carteira.application.position_metrics import MetricsInput, PositionMetrics, position_metrics
from carteira.domain.errors import DomainError
from carteira.domain.market import PriceHistoryProvider, Quote, QuoteProvider
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.custom_classes import ClassKey, PersonClasses, class_order
from carteira.domain.portfolio.metrics import price_vs_average_pct
from carteira.domain.portfolio.position import PortfolioState
from carteira.domain.portfolio.valuation import (
    ValuedPosition,
    allocation_weights,
    value_positions,
)

MAX_UPLOAD_BYTES = 2 * 1024 * 1024
_CENTS = Decimal("0.01")

TEMPLATE_CSV = "\n".join(
    [
        TEMPLATE_HEADER,
        "10/01/2026;ITSA4;compra;100;10,50;4,90;BRL;XP",
        "05/03/2026;MXRF11;compra;50;9,80;0;BRL;Inter",
        "02/06/2026;ITSA4;venda;40;12,30;4,90;BRL;XP",
        "15/04/2026;VOO;compra;0,5;480,25;0;USD;Avenue",
    ]
)

router = APIRouter(prefix="/portfolio", tags=["portfolio"])


class BrokerPartOut(BaseModel):
    broker: str | None
    pct: str


class PositionOut(BaseModel):
    ticker: str
    # Nome público ("Itaúsa"), que vem com a cotação; sem cotação, nulo.
    name: str | None = None
    quantity: str
    average_cost: str
    total_cost: str
    currency: str
    market_price: str | None = None
    market_value: str | None = None
    unrealized_profit: str | None = None
    unrealized_pct: str | None = None
    day_change_pct: str | None = None
    # (cotação - preço médio) / preço médio x 100: negativo = abaixo do PM.
    price_vs_average_pct: str | None = None
    quote_as_of: datetime | None = None
    # % sobre a carteira inteira da moeda (bolsa, renda fixa e outros, sem a reserva).
    weight_pct: str
    asset_class: str
    custom_class: CustomClassRef | None = None
    # Corretoras em que o ativo está, pelas negociações que a informam.
    brokers: list[str] = []
    # Quanto do ativo está em cada uma, em % (`broker` nulo = sem corretora informada).
    broker_split: list[BrokerPartOut] = []
    cost_pending: bool = False
    # Proventos recebidos do ativo (todo o histórico) e resultado com eles.
    income_received: str = "0.00"
    total_return: str | None = None
    total_return_pct: str | None = None
    # Quanto o valor da posição mudou desde o fechamento anterior.
    day_change: str | None = None
    ceiling_price: str | None = None
    # (teto - cotação) / teto x 100: positivo = abaixo do teto.
    ceiling_gap_pct: str | None = None
    bazin_ceiling: str | None = None
    # Base da sugestão: proventos recorrentes por cota em 12 meses e há quantos meses
    # seguidos o ativo está na carteira (até 12).
    recurring_per_share: str | None = None
    months_held: int | None = None
    # % do ativo na classe e, com meta, quanto falta (+) ou sobra (-) até ela.
    class_weight_pct: str = "0.00"
    target_pct: str | None = None
    target_gap: str | None = None


class SaleOut(BaseModel):
    trade_date: date
    ticker: str
    quantity: str
    proceeds: str
    cost_basis: str
    profit: str
    currency: str
    # Custo baixado inclui ações de bonificação ou subscrição com custo a informar.
    cost_pending: bool = False
    # Parte casada com compra do mesmo dia (day trade): fora do preço médio.
    day_trade: bool = False


class LineErrorOut(BaseModel):
    line: int
    message: str


class CurrencySummaryOut(BaseModel):
    currency: str
    total_cost: str
    realized_profit: str
    market_value: str | None = None
    unrealized_profit: str | None = None
    positions_without_quote: int = 0
    current_value: str
    # Renda fixa e outros fora da reserva; patrimônio = posições + esses investimentos.
    holdings_value: str = "0.00"
    net_worth: str = "0.00"
    # Proventos recebidos na moeda (todo o histórico) e o resultado das posições com
    # cotação somando os proventos de cada ativo.
    income_received: str = "0.00"
    total_return: str | None = None
    total_return_pct: str | None = None


class ClassSliceOut(BaseModel):
    currency: str
    asset_class: str
    custom_class: CustomClassRef | None = None
    current_value: str
    total_cost: str
    weight_pct: str
    target_pct: str | None = None
    positions: int
    target_gap: str | None = None


class TickerTargetOut(BaseModel):
    currency: str
    asset_class: str
    custom_class: CustomClassRef | None = None
    ticker: str
    target_pct: str


class YearCostsOut(BaseModel):
    year: int
    currency: str
    amount: str


class PreviewOut(BaseModel):
    source: str
    trades_read: int
    quotes_requested: bool
    errors: list[LineErrorOut]
    summary: list[CurrencySummaryOut]
    positions: list[PositionOut]
    realized: list[SaleOut]
    classes: list[ClassSliceOut]
    holdings: list[HoldingOut] = []
    ticker_targets: list[TickerTargetOut] = []
    # Todas as classes criadas pela pessoa, mesmo sem ativo (para as telas de classe e metas).
    custom_classes: list[CustomClassOut] = []
    # Custos lançados de compras e vendas, por ano (o mais recente primeiro).
    trading_costs: list[YearCostsOut] = []


@lru_cache(maxsize=1)
def yahoo_provider() -> YahooQuoteProvider:
    """Um por processo, para aproveitar o cache de cotações e o executor."""
    return YahooQuoteProvider()


def get_quote_provider() -> QuoteProvider:
    """Provedor padrão de cotações (substituível nos testes)."""
    return yahoo_provider()


@lru_cache(maxsize=1)
def _history_provider() -> IndexHistoryProvider:
    return IndexHistoryProvider(yahoo_provider())


def get_history_provider() -> PriceHistoryProvider:
    """Fechamentos diários: o IFIX pela B3 (ADR 0037), o resto pelo Yahoo; substituível nos
    testes."""
    return _history_provider()


def _summary(
    state: PortfolioState,
    valued: list[ValuedPosition],
    holdings: Sequence[HoldingView],
    extra: tuple[Mapping[str, PositionMetrics], MetricsInput],
) -> list[CurrencySummaryOut]:
    """Totais por moeda (somas em Decimal no servidor; a web só exibe)."""
    metrics, metrics_input = extra
    income: dict[Currency, Money] = {}
    for event in metrics_input.received():
        currency = event.amount.currency
        income[currency] = income.get(currency, Money.zero(currency)) + event.amount
    returns: dict[Currency, tuple[Money, Money]] = {}
    for item in valued:
        result = metrics[item.position.ticker].total_return
        if result is None:
            continue
        cost = item.position.total_cost
        previous = returns.get(
            cost.currency, (Money.zero(cost.currency), Money.zero(cost.currency))
        )
        returns[cost.currency] = (previous[0] + result, previous[1] + cost)
    others: dict[Currency, Money] = {}
    for view in outside_reserve(holdings):
        zero = Money.zero(view.currency)
        others[view.currency] = others.get(view.currency, zero) + view.summary.current_value
    costs: dict[Currency, Money] = {}
    profits: dict[Currency, Money] = {}
    market: dict[Currency, Money] = {}
    current: dict[Currency, Money] = {}
    unrealized: dict[Currency, Money] = {}
    missing: dict[Currency, int] = {}
    for item in valued:
        currency = item.position.total_cost.currency
        costs[currency] = costs.get(currency, Money.zero(currency)) + item.position.total_cost
        current[currency] = current.get(currency, Money.zero(currency)) + item.current_value
        if item.market_value is None or item.unrealized_profit is None:
            missing[currency] = missing.get(currency, 0) + 1
            continue
        market[currency] = market.get(currency, Money.zero(currency)) + item.market_value
        unrealized[currency] = (
            unrealized.get(currency, Money.zero(currency)) + item.unrealized_profit
        )
    for sale in state.realized:
        currency = sale.cost_basis.currency
        profits[currency] = profits.get(currency, Money.zero(currency)) + sale.profit
    return [
        CurrencySummaryOut(
            currency=currency,
            total_cost=_amount(costs.get(currency, Money.zero(currency))),
            realized_profit=_amount(profits.get(currency, Money.zero(currency))),
            market_value=_optional_amount(market.get(currency)),
            unrealized_profit=_optional_amount(unrealized.get(currency)),
            positions_without_quote=missing.get(currency, 0),
            current_value=_amount(current.get(currency, Money.zero(currency))),
            holdings_value=_amount(others.get(currency, Money.zero(currency))),
            net_worth=_amount(
                current.get(currency, Money.zero(currency))
                + others.get(currency, Money.zero(currency))
            ),
            income_received=_amount(income.get(currency, Money.zero(currency))),
            total_return=_optional_amount(returns[currency][0]) if currency in returns else None,
            total_return_pct=_return_pct(returns.get(currency)),
        )
        for currency in sorted(costs.keys() | profits.keys() | others.keys())
    ]


def _return_pct(totals: tuple[Money, Money] | None) -> str | None:
    if totals is None or totals[1].amount <= 0:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return _optional_pct(totals[0].amount / totals[1].amount * Decimal(100))


def _amount(money: Money) -> str:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return str(money.amount.quantize(_CENTS, rounding=ROUND_HALF_EVEN))


def _optional_amount(money: Money | None) -> str | None:
    return None if money is None else _amount(money)


def _optional_pct(value: Decimal | None) -> str | None:
    if value is None:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return str(value.quantize(_CENTS, rounding=ROUND_HALF_EVEN))


def _quantity(value: Decimal) -> str:
    return format(value.normalize(), "f")


@router.post("/preview", dependencies=[Depends(require_web_client)])
def preview(
    *,
    file: Annotated[UploadFile, File()],
    provider: Annotated[QuoteProvider, Depends(get_quote_provider)],
    quotes: Annotated[bool, Query(description="Busca cotações (envia só os tickers)")] = False,
) -> PreviewOut:
    # `def` (não async): o FastAPI roda no threadpool, então um arquivo pesado não
    # trava o event loop (nem o /health) enquanto é lido e calculado.
    content = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(content) > MAX_UPLOAD_BYTES:
        raise HTTPException(status.HTTP_413_CONTENT_TOO_LARGE, "Arquivo maior que 2 MB.")
    try:
        result = preview_portfolio(file.filename or "", content)
    except UnsupportedFileTypeError as exc:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, str(exc)) from None
    except DomainError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from None
    except ArithmeticError:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Valores do arquivo fora do intervalo aceito."
        ) from None

    return build_portfolio_response(result, quotes=quotes, provider=provider)


def build_portfolio_response(
    result: PortfolioPreview,
    *,
    quotes: bool,
    provider: QuoteProvider,
    classes: PersonClasses | None = None,
    targets: Targets | None = None,
    holdings: Sequence[HoldingView] = (),
    metrics: MetricsInput | None = None,
) -> PreviewOut:
    """Busca cotações (só com opt-in) e monta a resposta; erro de cálculo vira 422."""
    positions = sorted(result.state.positions.values(), key=lambda p: p.ticker)
    market_quotes = (
        provider.get_quotes({p.ticker: p.total_cost.currency for p in positions})
        if quotes and positions
        else {}
    )
    try:
        return _build_response(
            result,
            quotes=quotes,
            market_quotes=market_quotes,
            person=classes or PersonClasses(),
            targets=targets or {},
            holdings=holdings,
            metrics=metrics or MetricsInput(),
        )
    except (ArithmeticError, DomainError):
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT, "Valores fora do intervalo aceito."
        ) from None


def _build_response(
    result: PortfolioPreview,
    *,
    quotes: bool,
    market_quotes: Mapping[str, Quote],
    person: PersonClasses,
    targets: Targets,
    holdings: Sequence[HoldingView],
    metrics: MetricsInput,
) -> PreviewOut:
    positions = sorted(result.state.positions.values(), key=lambda p: p.ticker)
    valued = value_positions(positions, market_quotes)
    others = holding_values(holdings)
    weights = allocation_weights(valued, (other.current_value for other in others))
    classes = resolve_keys(((p.ticker, p.total_cost.currency) for p in positions), person)
    extras = position_metrics(valued, classes, metrics)
    return PreviewOut(
        source=result.source,
        trades_read=result.trades_read,
        quotes_requested=quotes,
        errors=[LineErrorOut(line=e.line, message=e.message) for e in result.errors],
        summary=_summary(result.state, valued, holdings, (extras, metrics)),
        positions=[
            _position_out(
                item,
                weights[item.position.ticker],
                classes[item.position.ticker],
                extras[item.position.ticker],
                result,
            )
            for item in valued
        ],
        ticker_targets=_ticker_targets_out(metrics.targets or {}),
        custom_classes=[
            custom_out(item)
            for item in sorted(person.custom.values(), key=lambda c: class_order(c.currency, c))
        ],
        classes=[_slice_out(s) for s in class_breakdown(valued, classes, targets, others)],
        holdings=[holding_out(view) for view in holdings],
        realized=[
            SaleOut(
                trade_date=s.trade_date,
                ticker=s.ticker,
                quantity=_quantity(s.quantity),
                proceeds=_amount(s.proceeds),
                cost_basis=_amount(s.cost_basis),
                profit=_amount(s.profit),
                currency=s.cost_basis.currency,
                cost_pending=s.cost_pending,
                day_trade=s.day_trade,
            )
            for s in result.state.realized
        ],
        trading_costs=[
            YearCostsOut(year=item.year, currency=item.amount.currency, amount=_amount(item.amount))
            for item in result.costs
        ],
    )


def _slice_out(item: ClassSlice) -> ClassSliceOut:
    return ClassSliceOut(
        currency=item.currency,
        asset_class=item.asset_class.value,
        custom_class=custom_ref(item.asset_class),
        current_value=_amount(item.current_value),
        total_cost=_amount(item.total_cost),
        weight_pct=_optional_pct(item.weight_pct) or "0.00",
        target_pct=_optional_pct(item.target_pct),
        positions=item.positions,
        target_gap=_optional_amount(item.target_gap),
    )


def _ticker_targets_out(targets: TickerTargets) -> list[TickerTargetOut]:
    return [
        TickerTargetOut(
            currency=currency,
            asset_class=asset_class.value,
            custom_class=custom_ref(asset_class),
            ticker=ticker,
            target_pct=_optional_pct(value) or "0.00",
        )
        for (currency, asset_class), values in sorted(
            targets.items(), key=lambda item: class_order(*item[0])
        )
        for ticker, value in sorted(values.items())
    ]


def _position_out(
    item: ValuedPosition,
    weight: Decimal,
    asset_class: ClassKey,
    extra: PositionMetrics,
    result: PortfolioPreview,
) -> PositionOut:
    position, quote = item.position, item.quote
    return PositionOut(
        ticker=position.ticker,
        name=None if quote is None else quote.name,
        quantity=_quantity(position.quantity),
        average_cost=_amount(position.average_cost),
        total_cost=_amount(position.total_cost),
        currency=position.total_cost.currency,
        market_price=None if quote is None else _amount(quote.price),
        market_value=_optional_amount(item.market_value),
        unrealized_profit=_optional_amount(item.unrealized_profit),
        unrealized_pct=_optional_pct(item.unrealized_pct),
        day_change_pct=None if quote is None else _optional_pct(quote.day_change_pct),
        # Preço médio incompleto (custo a informar) daria um "abaixo do PM" falso.
        price_vs_average_pct=None
        if quote is None or position.cost_pending
        else _optional_pct(price_vs_average_pct(quote.price, position.average_cost)),
        quote_as_of=None if quote is None else quote.as_of,
        weight_pct=_optional_pct(weight) or "0.00",
        asset_class=asset_class.value,
        custom_class=custom_ref(asset_class),
        brokers=list(result.brokers.get(position.ticker, ())),
        broker_split=[
            BrokerPartOut(broker=broker, pct=f"{pct:.4f}")
            for broker, pct in result.broker_split.get(position.ticker, ())
        ],
        cost_pending=position.cost_pending,
        income_received=_amount(extra.income),
        total_return=_optional_amount(extra.total_return),
        total_return_pct=_optional_pct(extra.total_return_pct),
        day_change=_optional_amount(extra.day_change),
        ceiling_price=None if extra.ceiling is None else _quantity(extra.ceiling.amount),
        ceiling_gap_pct=_optional_pct(extra.ceiling_gap_pct),
        bazin_ceiling=_optional_amount(extra.bazin_ceiling),
        recurring_per_share=None
        if extra.recurring_per_share is None
        else _quantity(round(extra.recurring_per_share, 8)),
        months_held=extra.months_held,
        class_weight_pct=_optional_pct(extra.class_weight_pct) or "0.00",
        target_pct=_optional_pct(extra.target_pct),
        target_gap=_optional_amount(extra.target_gap),
    )


def holding_values(holdings: Sequence[HoldingView]) -> list[ClassValue]:
    """Investimentos que entram nas classes e no plano (fora da reserva, com valor)."""
    return [
        ClassValue(
            currency=view.currency,
            asset_class=view.custom_class or view.asset_class,
            current_value=view.summary.current_value,
            total_cost=view.summary.deposits - view.summary.withdrawals
            if view.summary.deposits.amount >= view.summary.withdrawals.amount
            else Money.zero(view.currency),
        )
        for view in outside_reserve(holdings)
    ]


@router.get("/template.csv")
def template() -> Response:
    return Response(
        content=TEMPLATE_CSV + "\n",
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="modelo-carteira.csv"'},
    )
