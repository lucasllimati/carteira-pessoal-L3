"""Aplicações financeiras no exterior (Lei 14.754/2023): apuração anual, em dólar e em reais.

Regras (fonte e caso em `docs/fiscal/casos/exterior-001-apuracao-anual.md`):

- 15% sobre a parcela anual dos rendimentos, no ajuste anual, sem dedução nem faixa
  de isenção (art. 2º, § 1º), desde 1º/1/2024 (art. 49).
- Rendimentos: ganhos na venda de ações de entidades não controladas em bolsa no
  exterior, dividendos e variação cambial (art. 3º, § 1º); regime de caixa (§ 2º).
- Conversão: cotação de fechamento para **venda** da PTAX na data do fato gerador
  (art. 15; IN RFB 2.180/2024, art. 57). O custo usa a venda do dia da compra e a
  alienação a venda do dia da venda (decisão do dono em 2026-12-18, dúvida 1).
- Perdas compensam rendimentos do mesmo ano; a sobra vai para os anos seguintes, uma
  única vez (art. 9º, §§ 2º e 3º).
- Compra e venda do mesmo ativo no mesmo dia: a venda sai primeiro do que já havia em
  carteira e só depois das compras do dia (decisão do app, caso exterior-003, dúvida 33).
- Imposto pago no exterior deduz até o que o rendimento acrescenta ao imposto daqui
  (art. 4º, § 1º), convertido pela PTAX de **compra** do dia do pagamento (§ 2º), sem
  sobra para outro ano (§ 4º). Só vale com acordo ou reciprocidade (caput): para os EUA,
  o dono decidiu em 2026-12-18 que abate (dúvida 28), e `tax_due` já vem com o desconto.

Bens e Direitos (dúvida 10, decisão do dono em 18/12/2026, caso exterior-002): a posição
em 31/12 pelo custo, em dólar e em reais, cada compra convertida pela PTAX de venda do
seu dia (`foreign_holdings`); o código e a discriminação vêm de `domain/tax/irpf.py`.

Dia sem PTAX (fim de semana, feriado): usa a última publicada até `RATE_LOOKBACK_DAYS`
antes e diz qual (decisão do dono em 2026-12-18, dúvida 27). Sem cotação nesse
intervalo (falha na busca, não feriado), o ano não é apurado.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, localcontext

from carteira.domain.errors import DomainError, InvalidAmountError
from carteira.domain.ledger import CorporateEvent, LedgerEntry, Split, Trade
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.position import SaleResult, positions_at, replay
from carteira.domain.tax.rules import LegalSource, Versioned, in_force

USD, BRL = Currency.USD, Currency.BRL
_CENT = Decimal("0.01")
FIRST_YEAR = 2024  # Lei 14.754/2023, art. 49: efeitos a partir de 1º/1/2024
RATE_LOOKBACK_DAYS = 7

_LEI_14754 = "https://www.planalto.gov.br/ccivil_03/_ato2023-2026/2023/Lei/L14754.htm"
_IN_2180 = "https://www.normaslegais.com.br/legislacao/instrucao-normativa-rfb-2180-2024.htm"

SOURCES: tuple[LegalSource, ...] = (
    LegalSource("Lei 14.754/2023, art. 2º, § 1º (15% no ajuste anual)", _LEI_14754),
    LegalSource("Lei 14.754/2023, art. 3º, §§ 1º e 2º (rendimentos, caixa)", _LEI_14754),
    LegalSource("Lei 14.754/2023, art. 4º (imposto pago no exterior)", _LEI_14754),
    LegalSource("Lei 14.754/2023, art. 9º (compensação de perdas)", _LEI_14754),
    LegalSource("Lei 14.754/2023, art. 15 (PTAX de venda)", _LEI_14754),
    LegalSource("IN RFB 2.180/2024, arts. 10 e 57", _IN_2180),
)

FOREIGN_RATE: tuple[Versioned[Decimal], ...] = (
    Versioned(Decimal("0.15"), date(FIRST_YEAR, 1, 1), None, SOURCES),
)


class MissingRateError(DomainError):
    """Falta a PTAX de algum dia (nem a última publicada na semana anterior existe)."""

    def __init__(self, days: Iterable[date]) -> None:
        self.days = sorted(set(days))
        shown = ", ".join(day.strftime("%d/%m/%Y") for day in self.days[:5])
        super().__init__(f"PTAX indisponível para {shown}. Tente de novo mais tarde.")


@dataclass(frozen=True, slots=True)
class Rates:
    """PTAX do Banco Central por dia: `sell` (venda) e `buy` (compra), em R$ por US$."""

    sell: Mapping[date, Decimal]
    buy: Mapping[date, Decimal]


@dataclass(frozen=True, slots=True)
class Both:
    """O mesmo valor em dólar e em reais."""

    usd: Money
    brl: Money


@dataclass(frozen=True, slots=True)
class ForeignPayment:
    """Provento recebido no exterior: `received` líquido e `gross` bruto, se informado."""

    pay_date: date
    ticker: str
    kind: str
    received: Money
    gross: Money | None


@dataclass(frozen=True, slots=True)
class ForeignSale:
    day: date
    ticker: str
    quantity: Decimal
    proceeds: Both
    cost: Both
    profit: Both
    rate: Decimal  # PTAX de venda usada na alienação
    rate_day: date  # dia da cotação (pode ser anterior à venda)
    cost_pending: bool


@dataclass(frozen=True, slots=True)
class ForeignIncome:
    day: date
    ticker: str
    kind: str
    gross: Both
    withheld: Both
    rate: Decimal  # PTAX de venda do pagamento
    rate_day: date
    buy_rate: Decimal | None  # PTAX de compra do imposto pago lá fora
    buy_rate_day: date | None
    withheld_known: bool  # sem o bruto, não há o que deduzir
    credit: Money  # parte do imposto de lá que abate o daqui


@dataclass(frozen=True, slots=True)
class ForeignYear:
    year: int
    sales: tuple[ForeignSale, ...]
    income: tuple[ForeignIncome, ...]
    result: Both  # vendas + proventos do ano, antes de compensar perdas
    loss_before: Money
    base: Money
    loss_after: Money
    rate: Decimal
    tax_before_credit: Money
    credit: Money  # o que o imposto pago lá fora abate (art. 4º; dúvida 28)
    tax_due: Money
    sources: tuple[LegalSource, ...] = SOURCES


@dataclass(frozen=True, slots=True)
class ForeignHolding:
    """Bem do exterior em 31/12 do ano anterior e do ano, pelo custo (dólar e reais)."""

    ticker: str
    quantity_before: Decimal
    cost_before: Both
    quantity: Decimal
    cost: Both
    cost_pending: bool


def _cents(value: Decimal, rounding: str = ROUND_HALF_UP) -> Decimal:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return value.quantize(_CENT, rounding=rounding)


def _brl(value: Decimal) -> Money:
    return Money(_cents(value), BRL)


def _usd(value: Decimal) -> Money:
    return Money(_cents(value), USD)


def published_rate(table: Mapping[date, Decimal], day: date) -> tuple[Decimal, date] | None:
    """A cotação do dia, ou a última publicada até `RATE_LOOKBACK_DAYS` antes, e de quando é."""
    for back in range(RATE_LOOKBACK_DAYS + 1):
        candidate = day - timedelta(days=back)
        if candidate in table:
            return table[candidate], candidate
    return None


class _Resolver:
    def __init__(self, table: Mapping[date, Decimal]) -> None:
        self._table = table
        self.missing: set[date] = set()

    def get(self, day: date) -> tuple[Decimal, date]:
        found = published_rate(self._table, day)
        if found is None:
            self.missing.add(day)
            return Decimal(1), day  # só para seguir e juntar todos os dias que faltam
        return found


def _to_brl(entry: LedgerEntry, sell: _Resolver) -> LedgerEntry:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        if isinstance(entry, Trade):
            rate, _ = sell.get(entry.trade_date)
            return replace(
                entry,
                unit_price=Money(entry.unit_price.amount * rate, BRL),
                fees=Money(entry.fees.amount * rate, BRL),
            )
        if isinstance(entry, CorporateEvent):
            cost = entry.unit_cost
            if cost is None:
                return replace(entry, currency=BRL)
            rate, _ = sell.get(entry.event_date)
            return replace(entry, currency=BRL, unit_cost=Money(cost.amount * rate, BRL))
        return entry


def _require_usd(entries: Sequence[LedgerEntry], payments: Sequence[ForeignPayment]) -> None:
    for entry in entries:
        currency = (
            entry.unit_price.currency
            if isinstance(entry, Trade)
            else entry.currency
            if isinstance(entry, CorporateEvent)
            else USD
        )
        if currency is not USD:
            raise InvalidAmountError(f"{entry.ticker}: a apuração do exterior só lê dólar.")
    for paid in payments:
        if paid.received.currency is not USD or (
            paid.gross is not None and paid.gross.currency is not USD
        ):
            raise InvalidAmountError(f"{paid.ticker}: a apuração do exterior só lê dólar.")
        if paid.gross is not None and paid.gross.amount < paid.received.amount:
            raise InvalidAmountError(f"{paid.ticker}: valor bruto menor que o recebido.")


def _entry_day(entry: LedgerEntry) -> date:
    if isinstance(entry, Trade):
        return entry.trade_date
    if isinstance(entry, Split):
        return entry.ex_date
    return entry.event_date


def _sale(usd: SaleResult, brl: SaleResult, sell: _Resolver) -> ForeignSale:
    rate, rate_day = sell.get(usd.trade_date)
    proceeds = Both(_usd(usd.proceeds.amount), _brl(brl.proceeds.amount))
    cost = Both(_usd(usd.cost_basis.amount), _brl(brl.cost_basis.amount))
    return ForeignSale(
        day=usd.trade_date,
        ticker=usd.ticker,
        quantity=usd.quantity,
        proceeds=proceeds,
        cost=cost,
        profit=Both(proceeds.usd - cost.usd, proceeds.brl - cost.brl),
        rate=rate,
        rate_day=rate_day,
        cost_pending=usd.cost_pending or brl.cost_pending,
    )


def _sales(entries: Sequence[LedgerEntry], sell: _Resolver) -> list[ForeignSale]:
    converted = [_to_brl(entry, sell) for entry in entries]
    if sell.missing:
        raise MissingRateError(sell.missing)
    sales: list[ForeignSale] = []
    # A ordem de processamento depende só de data, tipo e posição: os passos casam.
    steps = zip(replay(entries, abroad=True), replay(converted, abroad=True), strict=True)
    for usd_step, brl_step in steps:
        if usd_step.sale is None or brl_step.sale is None:
            continue
        if usd_step.sale.trade_date.year >= FIRST_YEAR:
            sales.append(_sale(usd_step.sale, brl_step.sale, sell))
    return sales


def _income(paid: ForeignPayment, sell: _Resolver, buy: _Resolver) -> ForeignIncome:
    gross_usd = paid.gross if paid.gross is not None else paid.received
    rate, rate_day = sell.get(paid.pay_date)
    withheld_usd = gross_usd - paid.received
    buy_rate: Decimal | None = None
    buy_day: date | None = None
    withheld_brl = Money.zero(BRL)
    if paid.gross is not None and withheld_usd.amount > 0:
        buy_rate, buy_day = buy.get(paid.pay_date)
        withheld_brl = _brl(withheld_usd.amount * buy_rate)
    return ForeignIncome(
        day=paid.pay_date,
        ticker=paid.ticker,
        kind=paid.kind,
        gross=Both(_usd(gross_usd.amount), _brl(gross_usd.amount * rate)),
        withheld=Both(_usd(withheld_usd.amount), withheld_brl),
        rate=rate,
        rate_day=rate_day,
        buy_rate=buy_rate,
        buy_rate_day=buy_day,
        withheld_known=paid.gross is not None,
        credit=Money.zero(BRL),
    )


def _with_credits(
    income: list[ForeignIncome], base: Decimal, rate: Decimal, tax: Decimal
) -> tuple[list[ForeignIncome], Money]:
    """Art. 4º, § 1º: cada provento deduz até o imposto que ele acrescenta ao daqui."""
    left = tax
    credited: list[ForeignIncome] = []
    for item in income:
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            added = max(base, Decimal(0)) - max(base - item.gross.brl.amount, Decimal(0))
            limit = _cents(added * rate, ROUND_DOWN)
            credit = max(min(item.withheld.brl.amount, limit, left), Decimal(0))
        left -= credit
        credited.append(replace(item, credit=Money(credit, BRL)))
    return credited, Money(tax - left, BRL)


def _year(
    year: int,
    sales: list[ForeignSale],
    income: list[ForeignIncome],
    loss_before: Decimal,
) -> ForeignYear:
    rate = in_force(FOREIGN_RATE, date(year, 12, 31))
    usd_total = sum((s.profit.usd.amount for s in sales), Decimal(0)) + sum(
        (i.gross.usd.amount for i in income), Decimal(0)
    )
    result = sum((s.profit.brl.amount for s in sales), Decimal(0)) + sum(
        (i.gross.brl.amount for i in income), Decimal(0)
    )
    used = min(loss_before, max(result, Decimal(0)))
    loss_after = loss_before - used + max(-result, Decimal(0))
    base = max(result - used, Decimal(0))
    tax = _cents(base * rate)
    credited, credit = _with_credits(income, result - loss_before, rate, tax)
    return ForeignYear(
        year=year,
        sales=tuple(sales),
        income=tuple(credited),
        result=Both(_usd(usd_total), _brl(result)),
        loss_before=_brl(loss_before),
        base=_brl(base),
        loss_after=_brl(loss_after),
        rate=rate,
        tax_before_credit=_brl(tax),
        credit=credit,
        tax_due=_brl(tax - credit.amount),
    )


def foreign_year(
    entries: Sequence[LedgerEntry],
    payments: Sequence[ForeignPayment],
    rates: Rates,
    year: int,
) -> ForeignYear:
    """Apuração do ano `year` com as perdas que sobraram desde 2024.

    `entries` são os lançamentos em dólar dos ativos do exterior (todos os anos: o
    custo vem de antes); `payments`, os proventos recebidos lá fora.
    """
    in_force(FOREIGN_RATE, date(year, 12, 31))
    _require_usd(entries, payments)
    until = [entry for entry in entries if _entry_day(entry).year <= year]
    counted = [p for p in payments if FIRST_YEAR <= p.pay_date.year <= year]
    sell, buy = _Resolver(rates.sell), _Resolver(rates.buy)
    sales = _sales(until, sell)
    income = [_income(paid, sell, buy) for paid in counted]
    if sell.missing or buy.missing:
        raise MissingRateError(sell.missing | buy.missing)
    loss = Decimal(0)
    for each in range(FIRST_YEAR, year + 1):
        current = _year(
            each,
            [s for s in sales if s.day.year == each],
            sorted((i for i in income if i.day.year == each), key=lambda i: i.day),
            loss,
        )
        if each == year:
            return current
        loss = current.loss_after.amount
    raise AssertionError("ano fora do intervalo")  # pragma: no cover


def foreign_holdings(
    entries: Sequence[LedgerEntry], rates: Rates, year: int
) -> tuple[ForeignHolding, ...]:
    """Bens do exterior com posição em 31/12 de `year - 1` ou de `year`, pelo custo médio,
    em dólar e em reais (cada compra pela PTAX de venda do dia; nunca o valor de mercado).
    Falta de cotação de qualquer lançamento até o ano (compra ou venda, que baixa pelo custo
    médio em reais) levanta `MissingRateError` (nada é estimado). Ativo comprado e vendido
    dentro do ano não aparece: o resultado está nas vendas da apuração."""
    _require_usd(entries, [])
    ends = [date(year - 1, 12, 31), date(year, 12, 31)]
    until = [entry for entry in entries if _entry_day(entry).year <= year]
    sell = _Resolver(rates.sell)
    converted = [_to_brl(entry, sell) for entry in until]
    if sell.missing:
        raise MissingRateError(sell.missing)
    usd_before, usd_now = positions_at(until, ends, abroad=True)
    brl_before, brl_now = positions_at(converted, ends, abroad=True)
    zero = Both(_usd(Decimal(0)), _brl(Decimal(0)))
    held: list[ForeignHolding] = []
    for ticker in sorted(set(usd_before) | set(usd_now)):
        old, new = usd_before.get(ticker), usd_now.get(ticker)
        old_brl, new_brl = brl_before.get(ticker), brl_now.get(ticker)
        held.append(
            ForeignHolding(
                ticker=ticker,
                quantity_before=old.quantity if old else Decimal(0),
                cost_before=(
                    Both(_usd(old.total_cost.amount), _brl(old_brl.total_cost.amount))
                    if old and old_brl
                    else zero
                ),
                quantity=new.quantity if new else Decimal(0),
                cost=(
                    Both(_usd(new.total_cost.amount), _brl(new_brl.total_cost.amount))
                    if new and new_brl
                    else zero
                ),
                cost_pending=bool((new and new.cost_pending) or (old and old.cost_pending)),
            )
        )
    return tuple(held)


@dataclass(frozen=True, slots=True)
class DollarCost:
    """O que está aplicado num ativo do exterior hoje, em dólar e em reais."""

    ticker: str
    cost: Both
    cost_pending: bool


def dollar_costs(
    entries: Sequence[LedgerEntry], sell: Mapping[date, Decimal], today: date
) -> tuple[DollarCost, ...]:
    """Cada posição aberta pelo custo médio, com cada compra pela PTAX de venda do dia: a
    divisão dos dois é o dólar médio das compras. Informativo, não é apuração de imposto."""
    _require_usd(entries, [])
    until = [entry for entry in entries if _entry_day(entry) <= today]
    resolver = _Resolver(sell)
    converted = [_to_brl(entry, resolver) for entry in until]
    if resolver.missing:
        raise MissingRateError(resolver.missing)
    [usd] = positions_at(until, [today], abroad=True)
    [brl] = positions_at(converted, [today], abroad=True)
    return tuple(
        DollarCost(
            ticker=ticker,
            cost=Both(_usd(held.total_cost.amount), _brl(brl[ticker].total_cost.amount)),
            cost_pending=held.cost_pending,
        )
        for ticker, held in sorted(usd.items())
        if held.quantity > 0 and ticker in brl
    )
