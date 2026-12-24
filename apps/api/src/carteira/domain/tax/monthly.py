"""Apuração mensal do IR de renda variável no Brasil (operações comuns, FII e day trade).

Mecânica (fontes em `rules.py` e nos casos de `docs/fiscal/casos/`):

1. **Ações:** se o total das alienações de ações no mês for até o limite
   (`STOCK_EXEMPTION_LIMIT`), o resultado líquido positivo das ações no mês é isento
   (`exempt_gain`); resultado negativo continua sendo prejuízo a compensar.
2. **Grupos de compensação:** ações, ETF e BDR formam as operações comuns (15%); FII e
   Fiagro têm o seu grupo (20%); o day trade de ações, ETF e BDR tem o seu (20%, sem
   isenção). O prejuízo de um grupo só abate ganho do mesmo grupo, sem prazo.
3. **Imposto do grupo** = (resultado do mês - prejuízo usado) x alíquota, em centavos.
4. **IRRF** abate o imposto das **operações comuns e do day trade** do mês (o mesmo
   demonstrativo do programa); o que sobrar abate os meses
   seguintes **do mesmo ano** (o saldo do fim do ano vai para a declaração). Venda com
   nota de corretagem aplicada usa a parte dela no IRRF **impresso na nota** (o que foi
   retido, caso irrf-006); as demais são **estimadas** (0,005%; soma do mês até R$ 1,00
   dispensada). O IRRF do day trade é estimado: 1% do resultado positivo de cada dia
   (as perdas do mesmo dia compensam), sem dispensa por valor mínimo.
5. **DARF** abaixo do mínimo não é pago: soma-se ao dos meses seguintes. Vencimento no
   último dia útil do mês seguinte ao da apuração (IN RFB 1.585/2015, art. 56, § 5º).
   O Perguntão 2026 (pergunta 745) conta do mês da liquidação; usar o do pregão dá
   uma data igual ou anterior à real (nunca sugere pagar atrasado).

Day trade: as alienações em day trade de ações contam no limite de R$ 20 mil (lado
seguro: o limite fica mais perto), mas o ganho delas nunca é isento (art. 65, § 15). O
mês com day trade fica marcado para conferir com a nota (dúvida 5).

Custo incompleto (caso custos-002): a venda sem todo o custo conta o que falta como zero
(Lei 7.713/1988, art. 16, § 4º), e o resultado muda quando a compra entrar. As vendas
anteriores do mesmo ativo também mudam: a compra que falta pode ser de antes delas. O mês de
cada uma e os seguintes que usam o mesmo prejuízo ou o DARF pequeno dele ficam `uncertain`.
Só não é marcado o DARF que, corrigido, cairia abaixo do mínimo e somaria no mês seguinte.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_DOWN, ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, localcontext
from enum import StrEnum
from types import MappingProxyType

from carteira.domain.calendar import YearMonth
from carteira.domain.errors import InvalidTransactionError
from carteira.domain.ledger import require_business_date
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.tax.business_days import last_business_day
from carteira.domain.tax.rules import (
    DARF_CODE,
    DARF_MINIMUM,
    DAY_TRADE_WITHHOLDING_RATE,
    POOL_OF,
    RATES,
    RIGHTS_SALE_POOL,
    STOCK_EXEMPTION_LIMIT,
    WITHHOLDING_RATE,
    WITHHOLDING_WAIVER,
    SaleKind,
    TaxPool,
    in_force,
)

_CENT = Decimal("0.01")
# Venda com a data de liquidação (extrato) nos primeiros dias do mês pode ser de um
# pregão do mês anterior: os dois meses ficam como estimativa.
SETTLEMENT_SPILL_DAYS = 7
BRL = Currency.BRL
ZERO = Money.zero(BRL)
# Grupos que uma venda sem todo o custo deixa em dúvida. A compra que falta pode ser do
# mesmo dia (day trade): as operações comuns e o day trade andam juntos.
_DOUBTS: Mapping[TaxPool, frozenset[TaxPool]] = {
    TaxPool.COMMON: frozenset({TaxPool.COMMON, TaxPool.DAY_TRADE}),
    TaxPool.DAY_TRADE: frozenset({TaxPool.COMMON, TaxPool.DAY_TRADE}),
    TaxPool.FII: frozenset({TaxPool.FII}),
}


# Arredondamento em centavos: nenhuma fonte oficial define o modo (dúvida 16). Do lado
# seguro: imposto para cima no meio centavo, crédito de IRRF para baixo; o resultado do
# grupo vai a centavos (bancário) antes de compensar, como no Demonstrativo do programa.
TAX_ROUNDING = ROUND_HALF_UP
CREDIT_ROUNDING = ROUND_DOWN
RESULT_ROUNDING = ROUND_HALF_EVEN


def _cents(value: Decimal, rounding: str = RESULT_ROUNDING) -> Decimal:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return value.quantize(_CENT, rounding=rounding)


class WithholdingSource(StrEnum):
    """De onde veio o IRRF do mês: das notas, da estimativa ou de ambas."""

    NOTES = "notes"
    ESTIMATED = "estimated"
    MIXED = "mixed"


@dataclass(frozen=True, slots=True)
class TaxableSale:
    """Uma venda no mercado à vista no Brasil, em reais.

    `gross` = preço x quantidade (valor da alienação); `profit` = resultado já com os
    custos (valor líquido da venda - custo baixado pelo preço médio).
    """

    day: date
    ticker: str
    kind: SaleKind
    gross: Money
    profit: Money
    settlement_date: bool = False  # data do extrato (liquidação), não do pregão
    # Falta parte do custo: ação recebida sem custo informado ou venda aceita sem a compra.
    cost_pending: bool = False
    # Uma venda posterior do ativo mostra que falta uma compra, que pode ser de antes desta:
    # o preço médio daqui também mudaria.
    cost_may_change: bool = False
    # Unit (certificado de depósito de ações): entra como ação, mas a Receita não tem
    # posição oficial sobre a isenção (docs/fiscal/duvidas.md).
    is_unit: bool = False
    # A parte desta venda no IRRF impresso na nota de corretagem; `None` = sem nota.
    withheld: Money | None = None
    day_trade: bool = False  # parte casada com compra do mesmo dia

    def __post_init__(self) -> None:
        require_business_date(self.day, "Data da venda")
        object.__setattr__(self, "kind", SaleKind(self.kind))
        if self.gross.currency is not BRL or self.profit.currency is not BRL:
            raise InvalidTransactionError("A apuração mensal só vale para vendas em reais.")
        if self.gross.amount < 0:
            raise InvalidTransactionError("Valor da venda não pode ser negativo.")
        if self.withheld is not None and (
            self.withheld.currency is not BRL or self.withheld.amount < 0
        ):
            raise InvalidTransactionError("IRRF da nota deve ser em reais e positivo.")
        if self.day_trade and self.kind is SaleKind.FII:
            raise InvalidTransactionError("Day trade de FII não entra na apuração mensal.")

    @property
    def pool(self) -> TaxPool:
        if self.day_trade:
            return TaxPool.DAY_TRADE
        if self.kind is SaleKind.RIGHTS:
            return in_force(RIGHTS_SALE_POOL, self.day)  # direitos-001
        return POOL_OF[self.kind]


@dataclass(frozen=True, slots=True)
class PoolMonth:
    """Um grupo de compensação no mês (valores em reais)."""

    result: Money  # resultado tributável do mês, antes da compensação
    exempt_gain: Money  # ganho isento das ações (só nas operações comuns)
    loss_before: Money  # prejuízo a compensar no começo do mês
    loss_used: Money
    loss_after: Money
    taxable: Money  # base de cálculo
    rate: Decimal
    tax: Money


@dataclass(frozen=True, slots=True)
class MonthTax:
    month: YearMonth
    stock_sales: Money  # alienações de ações no mês (termômetro do limite)
    stock_exemption_limit: Money
    stock_exempt: bool
    pools: Mapping[TaxPool, PoolMonth] = field(hash=False)
    tax_due: Money
    withholding: Money  # IRRF do mês: o das notas mais o estimado (com o de day trade)
    withholding_day_trade: Money  # parte estimada do day trade (1% do resultado do dia)
    withholding_noted: Money  # a parte que veio impressa nas notas
    withholding_source: WithholdingSource  # pelas vendas, mesmo que o valor seja zero
    withholding_used: Money  # do mês e de meses anteriores do ano
    withholding_left: Money  # sobra para os meses seguintes do ano
    carried_in: Money  # DARF abaixo do mínimo vindo de meses anteriores
    darf: Money  # a pagar; zero quando fica abaixo do mínimo
    carried_out: Money  # vai para o próximo mês com imposto
    darf_code: str
    due_date: date | None
    estimated: bool  # alguma venda pode ter a data da liquidação
    cost_pending: bool  # alguma venda do mês tem o custo incompleto
    # O imposto pode mudar quando o custo entrar: o próprio mês, ou o prejuízo ou o DARF
    # pequeno que veio de um mês com venda de custo incompleto (caso custos-002).
    uncertain: bool
    # Grupos em que o prejuízo levado adiante (`loss_after`) ainda pode mudar.
    doubtful_losses: frozenset[TaxPool]
    units_exempt: bool  # mês isento com venda de unit: conferir com um contador
    day_trade: bool  # tem day trade: conferir com a nota (corretora e ordem dos negócios)
    sales: tuple[TaxableSale, ...]

    def __post_init__(self) -> None:
        object.__setattr__(self, "pools", MappingProxyType(dict(self.pools)))


def monthly_tax(
    sales: Iterable[TaxableSale],
    *,
    opening_losses: Mapping[TaxPool, Money] | None = None,
) -> list[MonthTax]:
    """Meses com venda, em ordem, com o prejuízo, o IRRF e o DARF carregados entre eles.

    `opening_losses`: prejuízo a compensar de antes do primeiro lançamento (informado
    pela pessoa). A ordem de `sales` não muda o resultado.
    """
    by_month: dict[YearMonth, list[TaxableSale]] = defaultdict(list)
    for item in sales:
        by_month[YearMonth.from_date(item.day)].append(item)
    estimated = _estimated_months(by_month)
    losses = {pool: (opening_losses or {}).get(pool, ZERO) for pool in TaxPool}
    if any(loss.amount < 0 or loss.currency is not BRL for loss in losses.values()):
        raise InvalidTransactionError("Prejuízo a compensar deve ser positivo e em reais.")
    withholding_left, carried = ZERO, ZERO
    doubtful: set[TaxPool] = set()
    carried_doubt = False
    result: list[MonthTax] = []
    for month in sorted(by_month):
        if result and result[-1].month.year != month.year:
            withholding_left = ZERO  # saldo de IRRF não passa de um ano para o outro
        items = tuple(sorted(by_month[month], key=_sale_order))
        doubtful.update(*(_DOUBTS[i.pool] for i in items if i.cost_pending or i.cost_may_change))
        month_tax = _month(
            month,
            items,
            losses,
            withholding_left,
            carried,
            estimated=month in estimated,
            uncertain=carried_doubt or any(item.pool in doubtful for item in items),
            doubtful=frozenset(doubtful),
        )
        losses = {pool: month_tax.pools[pool].loss_after for pool in TaxPool}
        withholding_left, carried = month_tax.withholding_left, month_tax.carried_out
        carried_doubt = month_tax.uncertain and carried.amount > 0
        result.append(month_tax)
    return result


def _sale_order(item: TaxableSale) -> tuple[date, str, str, Decimal, Decimal]:
    return (item.day, item.ticker, item.kind.value, item.gross.amount, item.profit.amount)


def _estimated_months(by_month: Mapping[YearMonth, list[TaxableSale]]) -> set[YearMonth]:
    flagged: set[YearMonth] = set()
    for month, items in by_month.items():
        for item in items:
            if item.settlement_date:
                flagged.add(month)
                if item.day.day <= SETTLEMENT_SPILL_DAYS:
                    flagged.add(month.previous())
    return flagged


def _month(
    month: YearMonth,
    items: tuple[TaxableSale, ...],
    losses: Mapping[TaxPool, Money],
    withholding_left: Money,
    carried_in: Money,
    *,
    estimated: bool,
    uncertain: bool,
    doubtful: frozenset[TaxPool],
) -> MonthTax:
    day = month.first_day()
    limit = Money(in_force(STOCK_EXEMPTION_LIMIT, day), BRL)
    stock_sales = _total(i.gross for i in items if i.kind is SaleKind.STOCK)
    exempt = stock_sales.amount <= limit.amount
    pools = {
        pool: _pool_month(pool, items, losses[pool], exempt=exempt, day=day) for pool in TaxPool
    }
    tax_due = _total(p.tax for p in pools.values())
    noted = _total(i.withheld for i in items if i.withheld is not None)
    day_trade_withholding = _day_trade_withholding(items, day)
    withholding = noted + _estimated_withholding(items, day) + day_trade_withholding
    available = withholding + withholding_left
    # O IRRF só abate o imposto das operações comuns e do day trade (mesmo demonstrativo):
    # o de FII do programa não tem a linha de IR fonte (dúvida 17). O que sobra segue
    # para os meses do ano.
    common_tax = pools[TaxPool.COMMON].tax + pools[TaxPool.DAY_TRADE].tax
    used = available if available.amount <= common_tax.amount else common_tax
    owed = tax_due - used + carried_in
    payable = owed.amount >= in_force(DARF_MINIMUM, day)
    return MonthTax(
        month=month,
        stock_sales=stock_sales,
        stock_exemption_limit=limit,
        stock_exempt=exempt,
        pools=pools,
        tax_due=tax_due,
        withholding=withholding,
        withholding_day_trade=day_trade_withholding,
        withholding_noted=noted,
        withholding_source=_withholding_source(items),
        withholding_used=used,
        withholding_left=available - used,
        carried_in=carried_in,
        darf=owed if payable else ZERO,
        carried_out=ZERO if payable else owed,
        darf_code=in_force(DARF_CODE, day),
        due_date=last_business_day(month.next()) if payable else None,
        estimated=estimated,
        cost_pending=any(i.cost_pending for i in items),
        uncertain=uncertain,
        doubtful_losses=doubtful,
        units_exempt=exempt and any(i.is_unit for i in items if i.kind is SaleKind.STOCK),
        day_trade=any(i.day_trade for i in items),
        sales=items,
    )


def _pool_month(
    pool: TaxPool,
    items: tuple[TaxableSale, ...],
    loss_before: Money,
    *,
    exempt: bool,
    day: date,
) -> PoolMonth:
    mine = [i for i in items if i.pool is pool]
    stock_net = _total(i.profit for i in mine if i.kind is SaleKind.STOCK)
    others = _total(i.profit for i in mine if i.kind is not SaleKind.STOCK)
    # Mês isento: o ganho líquido das ações sai da conta; prejuízo continua compensável.
    # Só nas operações comuns: a isenção não vale para day trade (art. 65, § 15).
    exempt = exempt and pool is TaxPool.COMMON
    exempt_gain = stock_net if exempt and stock_net.amount > 0 else ZERO
    exempt_gain = Money(_cents(exempt_gain.amount), BRL)
    result = Money(_cents((others + stock_net).amount), BRL) - exempt_gain
    rate = in_force(RATES[pool], day)
    if result.amount <= 0:
        loss_after = loss_before - result
        return PoolMonth(result, exempt_gain, loss_before, ZERO, loss_after, ZERO, rate, ZERO)
    used = loss_before if loss_before.amount <= result.amount else result
    taxable = result - used
    tax = Money(_cents(taxable.amount * rate, TAX_ROUNDING), BRL)
    return PoolMonth(result, exempt_gain, loss_before, used, loss_before - used, taxable, rate, tax)


def _withholding_source(items: tuple[TaxableSale, ...]) -> WithholdingSource:
    noted = sum(1 for item in items if item.withheld is not None)
    if not noted:
        return WithholdingSource.ESTIMATED
    return WithholdingSource.NOTES if noted == len(items) else WithholdingSource.MIXED


def _estimated_withholding(items: tuple[TaxableSale, ...], day: date) -> Money:
    """IRRF estimado das vendas sem nota: 0,005%. A soma do mês até R$ 1,00 é dispensada,
    e a conta da dispensa olha todas as vendas do mês, com e sem nota.

    Lei 11.033/2004, art. 2º, §§ 4º e 5º (o limite olha a soma de todas as operações do
    mês). Supõe uma corretora só: com várias, cada uma retém sobre as suas.
    """
    rate, waiver = in_force(WITHHOLDING_RATE, day), in_force(WITHHOLDING_WAIVER, day)
    common = [item for item in items if not item.day_trade]  # day trade tem o seu (1%)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        month = sum((item.gross.amount for item in common), Decimal(0)) * rate
        raw = sum((i.gross.amount for i in common if i.withheld is None), Decimal(0)) * rate
    # A dispensa olha o valor sem arredondar; o crédito estimado vai para baixo.
    return Money(_cents(raw, CREDIT_ROUNDING) if month > waiver else Decimal(0), BRL)


def _day_trade_withholding(items: tuple[TaxableSale, ...], day: date) -> Money:
    """IRRF estimado do day trade: 1% do resultado positivo de cada dia, somando os
    ativos (as perdas do mesmo dia compensam). Supõe uma corretora só (dúvida 15).
    """
    rate = in_force(DAY_TRADE_WITHHOLDING_RATE, day)
    by_day: defaultdict[date, Decimal] = defaultdict(Decimal)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for item in items:
            if item.day_trade:
                by_day[item.day] += item.profit.amount
        # Retido dia a dia: cada dia vai a centavos para baixo (crédito do lado seguro).
        total = sum(
            (_cents(max(net, Decimal(0)) * rate, CREDIT_ROUNDING) for net in by_day.values()),
            Decimal(0),
        )
    return Money(total, BRL)


def _total(values: Iterable[Money]) -> Money:
    total = ZERO
    for value in values:
        total += value
    return total
