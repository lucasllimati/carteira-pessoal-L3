"""E se eu vender? Resultado e imposto de uma venda que ainda não aconteceu.

A venda entra só na memória: o ledger salvo é reproduzido sem ela e com ela, e a
diferença é o efeito da venda. Nenhuma regra fiscal nova: quem apura é o mesmo motor do
imposto mensal (`tax_report_from`). Comparar o mês inteiro, e não multiplicar o lucro
pela alíquota, pega o que depende das outras vendas: o limite de R$ 20 mil (a venda pode
tirar a isenção das que já foram feitas no mês), o prejuízo acumulado e o DARF mínimo.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace
from decimal import Decimal

from carteira.application.tax import KIND_OF_CLASS, TaxData, tax_report_from
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import InsufficientPositionError
from carteira.domain.ledger import LedgerEntry, Trade
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.position import PortfolioState, build_portfolio
from carteira.domain.tax.monthly import MonthTax
from carteira.domain.tax.rules import SaleKind, TaxPool

NOT_MAIN = (
    "O imposto do app considera só a carteira principal. Nesta carteira a simulação mostra "
    "o resultado, sem o imposto."
)
_NOTHING = Money.zero(Currency.BRL)


@dataclass(frozen=True, slots=True)
class SaleTax:
    """O imposto do mês da venda, sem ela e com ela."""

    before: MonthTax | None  # None = o mês ainda não tem venda
    after: MonthTax
    is_stock: bool
    unit_exempt: bool  # unit tratada como isenta: sem posição oficial da Receita
    # Uma data pode ser a da liquidação (extrato): o mês, ou o day trade, pode ser outro.
    estimated: bool

    @property
    def extra_tax(self) -> Money:
        """Quanto o imposto do mês muda com a venda (negativo = o prejuízo abate)."""
        return self.after.tax_due - (self.before.tax_due if self.before else _NOTHING)

    @property
    def stock_sales_before(self) -> Money:
        return self.before.stock_sales if self.before else _NOTHING

    @property
    def exempt(self) -> bool:
        """O mês, com a venda, tem lucro isento de ações."""
        return self.after.pools[TaxPool.COMMON].exempt_gain.amount > 0

    @property
    def loses_exemption(self) -> bool:
        """Havia lucro isento no mês e a venda faz passar do limite."""
        return (
            self.before is not None
            and self.before.pools[TaxPool.COMMON].exempt_gain.amount > 0
            and not self.after.stock_exempt
        )

    @property
    def loss_changes(self) -> dict[TaxPool, Money]:
        """Prejuízo a compensar por grupo: positivo = sobra mais; negativo = a venda usa.

        Nunca somado: o prejuízo de um grupo não abate o lucro de outro.
        """
        changes: dict[TaxPool, Money] = {}
        for pool, after in self.after.pools.items():
            start = self.before.pools[pool].loss_after if self.before else after.loss_before
            if after.loss_after != start:
                changes[pool] = after.loss_after - start
        return changes


@dataclass(frozen=True, slots=True)
class SaleSimulation:
    trade: Trade
    quantity_left: Decimal
    proceeds: Money  # preço x quantidade - custos
    profit: Money
    day_trade: bool
    cost_pending: bool
    tax: SaleTax | None
    tax_note: str | None  # por que o imposto (ou parte dele) não foi calculado

    @property
    def cost_basis(self) -> Money:
        return self.proceeds - self.profit

    @property
    def net_after_tax(self) -> Money | None:
        return None if self.tax is None else self.proceeds - self.tax.extra_tax


def simulate_sale(data: TaxData, sale: Trade, *, main: bool) -> SaleSimulation:
    """Efeito da venda `sale` sobre o ledger de `data`, sem gravar nada.

    `main`: a carteira é a principal (só ela entra no imposto do app).
    """
    mine = [entry for entry in data.entries if entry.ticker == sale.ticker]
    before, after = build_portfolio(mine), build_portfolio([*mine, sale])
    held = before.positions.get(sale.ticker)
    if held is None:  # só o que está em carteira pode ser simulado
        raise InsufficientPositionError(sale.ticker, requested=sale.quantity, held=Decimal(0))
    left = after.positions.get(sale.ticker)
    tax, note = _tax(data, sale) if main else (None, NOT_MAIN)
    today = [item for item in after.realized if item.trade_date == sale.trade_date]
    return SaleSimulation(
        trade=sale,
        quantity_left=left.quantity if left is not None else Decimal(0),
        proceeds=sale.gross_value - sale.fees,
        # Pela diferença: com outra venda ou compra no mesmo dia, as médias do dia mudam.
        profit=_profit(after, sale) - _profit(before, sale),
        day_trade=any(item.day_trade for item in today),
        cost_pending=any(item.cost_pending for item in today),
        tax=tax,
        tax_note=note,
    )


def _profit(state: PortfolioState, sale: Trade) -> Money:
    total = Money.zero(sale.unit_price.currency)
    for item in state.realized:
        if item.profit.currency is total.currency:
            total += item.profit
    return total


def _tax(data: TaxData, sale: Trade) -> tuple[SaleTax | None, str | None]:
    flagged: list[tuple[LedgerEntry, bool]] = [*data.flagged, (sale, False)]
    base, simulated = tax_report_from(data), tax_report_from(replace(data, flagged=flagged))
    note = next(
        (
            item.reason
            for item in simulated.outside
            if item.ticker == sale.ticker and item.day == sale.trade_date
        ),
        None,
    )
    month = YearMonth.from_date(sale.trade_date)
    after = _month(simulated.months, month)
    inside = after is not None and any(
        item.ticker == sale.ticker and item.day == sale.trade_date for item in after.sales
    )
    if after is None or not inside:
        return None, note
    kind = KIND_OF_CLASS.get(data.classes[sale.ticker])
    mine = [s for s in after.sales if s.ticker == sale.ticker and s.day == sale.trade_date]
    # `MonthTax.estimated` só olha as vendas; a compra do extrato de hoje também pode ter
    # sido feita dias antes, e aí a venda não seria day trade.
    settled_buy = any(item.day_trade for item in mine) and any(
        flag
        and isinstance(entry, Trade)
        and entry.ticker == sale.ticker
        and entry.trade_date == sale.trade_date
        for entry, flag in data.flagged
    )
    effect = SaleTax(
        before=_month(base.months, month),
        after=after,
        is_stock=kind is SaleKind.STOCK,
        unit_exempt=after.stock_exempt and any(item.is_unit for item in mine),
        estimated=after.estimated or settled_buy,
    )
    return effect, note


def _month(months: Iterable[MonthTax], wanted: YearMonth) -> MonthTax | None:
    return next((item for item in months if item.month == wanted), None)
