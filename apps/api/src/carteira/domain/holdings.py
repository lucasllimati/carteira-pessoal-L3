"""Investimentos acompanhados pelo valor: renda fixa, Tesouro, fundos, cripto, conta.

Sem código na bolsa nem cotação: a pessoa (ou o extrato da B3) informa aportes,
resgates e, de tempos em tempos, o **saldo** (valor atual naquela data). O rendimento
sai dos saldos:

- aporte soma ao valor; resgate subtrai;
- resgate maior que o valor (vencimento com juros, sem saldo informado antes): o
  excesso é rendimento e o valor zera;
- saldo informado: rendimento += saldo - valor anterior; o valor passa a ser o saldo;
- sem nenhum saldo, valor = aportes - resgates e o rendimento é zero;
- saldo informado com o valor em zero (cadastro com "o saldo que tenho hoje") é o
  valor de partida: conta como aplicado, não como rendimento;
- resgate com o valor em zero (extrato que começa no meio, sem a aplicação) não diz
  quanto rendeu: o capital entra e sai junto, sem rendimento, e o investimento fica
  marcado como histórico incompleto;
- encerramento (vencimento sem valor no extrato da B3): sai o valor que houver, sem
  inventar rendimento; um saldo informado no mesmo dia define o valor final.

Na mesma data: aportes, resgates, saldo (o saldo ao fim do dia) e encerramento.
Valor zero com movimentos = investimento encerrado.

Rendimento do mês = soma do rendimento reconhecido no mês (quando o saldo é
informado). O % do mês usa o método de Modified Dietz: rendimento ÷ (valor no início
do mês + cada aporte ou resgate ponderado pelos dias que ficou no mês); de um resgate
acima do valor só o principal conta como fluxo (o resto é o rendimento). Sem saldo
informado no mês, o mês fica "sem dado".

Períodos de avaliação (`valuation_periods`): de um saldo informado ao seguinte (ou do
primeiro aporte, ou do valor de partida, ao primeiro saldo), com o rendimento e a base
pelo mesmo método. São a base da comparação com o CDI, que vale para o mesmo intervalo
de dias, qualquer que seja a frequência com que a pessoa informa o saldo.
"""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from enum import StrEnum

from carteira.domain.calendar import YearMonth, month_range
from carteira.domain.errors import InvalidTransactionError
from carteira.domain.ledger import require_business_date
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money

_HUNDRED = Decimal(100)
MAX_RESERVE_MONTHS = 120


class HoldingEntryKind(StrEnum):
    DEPOSIT = "deposit"  # aporte
    WITHDRAWAL = "withdrawal"  # resgate
    BALANCE = "balance"  # saldo informado
    CLOSE = "close"  # encerramento: sai tudo, valor sem informar


_ORDER = {
    HoldingEntryKind.DEPOSIT: 0,
    HoldingEntryKind.WITHDRAWAL: 1,
    HoldingEntryKind.BALANCE: 2,
    HoldingEntryKind.CLOSE: 3,
}


_CENT = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class HoldingEntry:
    entry_date: date
    kind: HoldingEntryKind
    amount: Money

    def __post_init__(self) -> None:
        require_business_date(self.entry_date, "Data")
        try:
            object.__setattr__(self, "kind", HoldingEntryKind(self.kind))
        except ValueError:
            raise InvalidTransactionError("Tipo de movimento desconhecido.") from None
        if self.kind is HoldingEntryKind.CLOSE:
            if self.amount.amount != 0:
                raise InvalidTransactionError("Encerramento não tem valor.")
        elif self.kind is HoldingEntryKind.BALANCE:
            if self.amount.amount < 0:
                raise InvalidTransactionError("Saldo não pode ser negativo.")
        elif self.amount.amount <= 0:
            raise InvalidTransactionError("Valor do aporte ou resgate deve ser positivo.")


@dataclass(frozen=True, slots=True)
class HoldingSummary:
    currency: Currency
    deposits: Money
    withdrawals: Money
    current_value: Money
    yield_amount: Money
    as_of: date | None  # data do último saldo informado
    incomplete: bool = False  # resgate sem aplicação conhecida (histórico incompleto)

    @property
    def closed(self) -> bool:
        return self.current_value.amount == 0 and self.deposits.amount > 0

    @property
    def yield_pct(self) -> Decimal | None:
        """Rendimento sobre o total aportado (simples; não é rentabilidade no tempo)."""
        if self.deposits.amount <= 0:
            return None
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            return self.yield_amount.amount / self.deposits.amount * _HUNDRED


@dataclass(frozen=True, slots=True)
class _Step:
    entry: HoldingEntry
    value_after: Decimal
    yield_delta: Decimal
    deposited: Decimal
    withdrawn: Decimal  # no encerramento, o valor que havia
    implicit: bool = False  # valor de partida ou capital desconhecido (sem rendimento)

    @property
    def principal_flow(self) -> Decimal:
        """Aporte menos o principal que saiu (o excesso de um resgate é rendimento)."""
        over_withdrawal = self.entry.kind is HoldingEntryKind.WITHDRAWAL and self.yield_delta > 0
        out = self.withdrawn - self.yield_delta if over_withdrawal else self.withdrawn
        return self.deposited - out


def _steps(entries: Iterable[HoldingEntry], currency: Currency) -> Iterator[_Step]:
    ordered = sorted(
        enumerate(entries), key=lambda item: (item[1].entry_date, _ORDER[item[1].kind], item[0])
    )
    value = Decimal(0)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for _, entry in ordered:
            if entry.amount.currency != currency:
                raise InvalidTransactionError("Movimento em moeda diferente do investimento.")
            amount = entry.amount.amount
            gained = deposited = withdrawn = Decimal(0)
            implicit = False
            if entry.kind is HoldingEntryKind.DEPOSIT:
                deposited = amount
                value += amount
            elif entry.kind is HoldingEntryKind.WITHDRAWAL and value == 0:
                # Sem capital conhecido: entra e sai junto, sem rendimento.
                deposited = withdrawn = amount
                implicit = True
            elif entry.kind is HoldingEntryKind.WITHDRAWAL:
                withdrawn = amount
                gained = max(amount - value, Decimal(0))
                value = max(value - amount, Decimal(0))
            elif entry.kind is HoldingEntryKind.CLOSE:
                withdrawn, value = value, Decimal(0)
            elif value == 0 and amount > 0:
                # Saldo sem nada antes: é o valor de partida, não rendimento.
                deposited = value = amount
                implicit = True
            else:
                gained = amount - value
                value = amount
            yield _Step(entry, value, gained, deposited, withdrawn, implicit)


def summarize_holding(entries: Iterable[HoldingEntry], currency: Currency) -> HoldingSummary:
    deposits = withdrawals = gained = value = Decimal(0)
    as_of: date | None = None
    incomplete = False
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for step in _steps(entries, currency):
            deposits += step.deposited
            withdrawals += step.withdrawn
            if step.entry.kind is HoldingEntryKind.BALANCE:
                as_of = step.entry.entry_date
            if step.implicit and step.entry.kind is HoldingEntryKind.WITHDRAWAL:
                incomplete = True
            gained += step.yield_delta
            value = step.value_after
    return HoldingSummary(
        currency=currency,
        deposits=Money(deposits, currency),
        withdrawals=Money(withdrawals, currency),
        current_value=Money(value, currency),
        yield_amount=Money(gained, currency),
        as_of=as_of,
        incomplete=incomplete,
    )


def invested_at(entries: Iterable[HoldingEntry], currency: Currency, until: date) -> Money:
    """Valor aplicado em `until`: o custo do que ainda está investido, arredondado em centavos.

    Para Bens e Direitos de renda fixa e Tesouro (dúvida 11, decisões do dono em 18/12/2026;
    Lei 9.250/1995, art. 25: bens pelo valor de aquisição). O rendimento informado nos
    saldos não entra. Um resgate parcial abate o custo proporcional à parte do saldo que
    saiu (aplicado * saldo depois / saldo antes), como os informes dos bancos costumam
    trazer. O valor de partida (saldo sem nada antes) conta como aplicado. Investimento
    zerado volta a zero: um aporte depois dele começa do zero.
    """
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        total = sum((cost for _, cost in cost_lots(entries, currency, until)), Decimal(0))
        total = total.quantize(_CENT, ROUND_HALF_EVEN)
    return Money(total, currency)


def cost_lots(
    entries: Iterable[HoldingEntry], currency: Currency, until: date
) -> list[tuple[date, Decimal]]:
    """O custo do que está investido em `until`, por data de aplicação (sem arredondar).

    Cada aporte (e o valor de partida) é um lote com a sua data; um resgate parcial reduz
    todos os lotes na proporção do saldo que saiu (a regra de `invested_at`); zerado,
    recomeça do zero. Serve ao prazo de cada aplicação no IR estimado (caso rf-001).
    """
    lots: list[tuple[date, Decimal]] = []
    value = Decimal(0)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for step in _steps(entries, currency):
            if step.entry.entry_date > until:
                break
            if step.value_after == 0:
                # Zerado (resgate total, encerramento) não tem mais nada aplicado.
                lots = []
            elif step.entry.kind is HoldingEntryKind.WITHDRAWAL and not step.implicit:
                lots = [(day, cost * step.value_after / value) for day, cost in lots]
            elif step.deposited > 0:
                lots.append((step.entry.entry_date, step.deposited))
            value = step.value_after
    return lots


@dataclass(frozen=True, slots=True)
class InvestedCaveats:
    """Ressalvas do valor aplicado em uma data (caso irpf-007)."""

    started_by_balance: bool  # o aplicado vem de um saldo informado (com rendimento antigo)
    incomplete: bool  # houve resgate sem aplicação lançada até a data


def invested_caveats(
    entries: Iterable[HoldingEntry], currency: Currency, until: date
) -> InvestedCaveats:
    """As ressalvas de `invested_at` olhando só até `until`: o último recomeço (primeiro
    movimento ou o primeiro depois de zerado) foi um saldo informado? Houve resgate sem
    capital conhecido?"""
    started = incomplete = False
    for step in _steps(entries, currency):
        if step.entry.entry_date > until:
            break
        if step.implicit and step.entry.kind is HoldingEntryKind.WITHDRAWAL:
            incomplete = True
        if step.value_after == 0:
            started = False
        elif step.implicit:
            started = True
    return InvestedCaveats(started_by_balance=started, incomplete=incomplete)


def curve_basis(entries: Iterable[HoldingEntry], currency: Currency) -> list[tuple[date, Decimal]]:
    """Fluxos para a marcação na curva: o último saldo conhecido e o que veio depois.

    Sem saldo informado, todos os aportes e resgates. Investimento zerado (encerrado,
    resgatado por inteiro) não tem curva: lista vazia.
    """
    flows: list[tuple[date, Decimal]] = []
    value = Decimal(0)
    for step in _steps(entries, currency):
        day, kind = step.entry.entry_date, step.entry.kind
        value = step.value_after
        if value == 0:
            flows = []
        elif kind is HoldingEntryKind.BALANCE:
            flows = [(day, value)]
        elif kind is HoldingEntryKind.DEPOSIT:
            flows.append((day, step.deposited))
        elif kind is HoldingEntryKind.WITHDRAWAL:
            flows.append((day, -step.withdrawn))
    return flows if value > 0 else []


@dataclass(frozen=True, slots=True)
class CurveStart:
    """O investimento desde a aplicação: o dinheiro que entrou e saiu e os saldos informados."""

    flows: list[tuple[date, Decimal]]
    balances: list[tuple[date, Decimal]]  # sem o valor de partida, que é a própria aplicação


def curve_since_start(entries: Iterable[HoldingEntry], currency: Currency) -> CurveStart | None:
    """Os fluxos desde o começo, para comparar a curva da taxa combinada com os saldos.

    Diferente de `curve_basis`, o saldo informado no meio não recomeça a conta: ele é o real
    que se compara. Zerado, recomeça do zero; `None` quando não há nada investido.
    """
    flows: list[tuple[date, Decimal]] = []
    balances: dict[date, Decimal] = {}
    value = Decimal(0)
    for step in _steps(entries, currency):
        day, value = step.entry.entry_date, step.value_after
        if value == 0:
            flows, balances = [], {}
        elif step.entry.kind is HoldingEntryKind.BALANCE and not step.implicit:
            balances[day] = value
        elif step.deposited > 0:
            flows.append((day, step.deposited))
        else:
            flows.append((day, -step.withdrawn))
    return CurveStart(flows, sorted(balances.items())) if value > 0 else None


@dataclass(frozen=True, slots=True)
class HoldingMark:
    """Valor do investimento depois de um movimento e o dinheiro que entrou ou saiu nele."""

    day: date
    value: Decimal
    deposited: Decimal
    withdrawn: Decimal


def value_marks(entries: Iterable[HoldingEntry], currency: Currency) -> list[HoldingMark]:
    """Um marco por movimento, para somar o investimento a uma série de valor.

    O valor de partida (primeiro saldo, sem aporte antes) entra como aporte; o resgate sem
    capital conhecido entra e sai junto, então não move nada.
    """
    marks: list[HoldingMark] = []
    for step in _steps(entries, currency):
        unknown = step.implicit and step.entry.kind is HoldingEntryKind.WITHDRAWAL
        deposited = Decimal(0) if unknown else step.deposited
        withdrawn = Decimal(0) if unknown else step.withdrawn
        marks.append(HoldingMark(step.entry.entry_date, step.value_after, deposited, withdrawn))
    return marks


def cash_moves(entries: Iterable[HoldingEntry], currency: Currency) -> list[tuple[date, Decimal]]:
    """Dinheiro que entrou (+) e saiu (-), para o aporte do mês.

    Saldo informado, inclusive o de partida, não é dinheiro novo. O resgate conta pelo
    valor, mesmo sem a aplicação conhecida: quem reaplica o mesmo dinheiro fica no zero.
    O encerramento sem valor sai pelo último valor conhecido: se o título pagou juros que
    ninguém informou e tudo foi reaplicado, os juros aparecem como dinheiro novo (informar
    o saldo no dia do vencimento resolve).
    """
    moves: list[tuple[date, Decimal]] = []
    for step in _steps(entries, currency):
        if step.entry.kind is HoldingEntryKind.DEPOSIT:
            moves.append((step.entry.entry_date, step.deposited))
        elif step.entry.kind is not HoldingEntryKind.BALANCE and step.withdrawn:
            moves.append((step.entry.entry_date, -step.withdrawn))
    return moves


@dataclass(frozen=True, slots=True)
class MonthYield:
    month: YearMonth
    amount: Money
    base: Money  # valor no início + fluxos ponderados pelos dias no mês (Modified Dietz)
    known: bool  # houve saldo informado (ou resgate acima do valor) no mês

    @property
    def pct(self) -> Decimal | None:
        if not self.known or self.base.amount <= 0:
            return None
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            return self.amount.amount / self.base.amount * _HUNDRED


def monthly_yield(
    entries: Sequence[HoldingEntry], currency: Currency, until: YearMonth
) -> list[MonthYield]:
    """Rendimento mês a mês, do primeiro movimento até `until`, sem buracos."""
    if not entries:
        return []
    gained: dict[YearMonth, Decimal] = {}
    flows: dict[YearMonth, Decimal] = {}
    known: set[YearMonth] = set()
    end_value: dict[YearMonth, Decimal] = {}
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for step in _steps(entries, currency):
            month = YearMonth.from_date(step.entry.entry_date)
            days = Decimal(month.last_day().day)
            # Peso = dias em que o dinheiro ficou no mês (aporte no dia 1 conta o mês todo).
            weight = (days - Decimal(step.entry.entry_date.day - 1)) / days
            flows[month] = flows.get(month, Decimal(0)) + step.principal_flow * weight
            measured = step.entry.kind is HoldingEntryKind.BALANCE or step.yield_delta
            if measured and not step.implicit:
                known.add(month)
            gained[month] = gained.get(month, Decimal(0)) + step.yield_delta
            end_value[month] = step.value_after
        first = min(YearMonth.from_date(e.entry_date) for e in entries)
        series: list[MonthYield] = []
        carried = Decimal(0)
        for month in month_range(first, max(first, until)):
            base = carried + flows.get(month, Decimal(0))
            series.append(
                MonthYield(
                    month=month,
                    amount=Money(gained.get(month, Decimal(0)), currency),
                    base=Money(base, currency),
                    known=month in known,
                )
            )
            carried = end_value.get(month, carried)
    return series


def combine_monthly(series_list: Iterable[Sequence[MonthYield]]) -> list[MonthYield]:
    """Soma as séries de vários investimentos da mesma moeda, mês a mês.

    A base do mês soma só os investimentos com saldo informado naquele mês (os outros
    não disseram quanto renderam e diluiriam o %).
    """
    by_month: dict[YearMonth, list[MonthYield]] = {}
    for series in series_list:
        for item in series:
            by_month.setdefault(item.month, []).append(item)
    combined: list[MonthYield] = []
    for month in sorted(by_month):
        items = by_month[month]
        known = [item for item in items if item.known]
        currency = items[0].amount.currency
        amount = Money.zero(currency)
        for item in items:
            amount += item.amount
        base = Money.zero(currency)
        for item in known or items:
            base += item.base
        combined.append(MonthYield(month=month, amount=amount, base=base, known=bool(known)))
    return combined


@dataclass(frozen=True, slots=True)
class ReserveGoal:
    """Meta da reserva de emergência: meses de custo de vida."""

    monthly_cost: Money
    months: int

    def __post_init__(self) -> None:
        if self.monthly_cost.amount <= 0:
            raise InvalidTransactionError("Custo mensal deve ser positivo.")
        if (
            not isinstance(self.months, int)
            or isinstance(self.months, bool)
            or not 1 <= self.months <= MAX_RESERVE_MONTHS
        ):
            raise InvalidTransactionError(f"Meses de reserva: de 1 a {MAX_RESERVE_MONTHS}.")

    @property
    def target(self) -> Money:
        return self.monthly_cost * Decimal(self.months)


def months_covered(value: Money, goal: ReserveGoal) -> Decimal:
    """Quantos meses de custo a reserva cobre hoje."""
    if value.currency != goal.monthly_cost.currency:
        raise InvalidTransactionError("Reserva e meta em moedas diferentes.")
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return value.amount / goal.monthly_cost.amount


@dataclass(frozen=True, slots=True)
class ValuationPeriod:
    """De um saldo conhecido ao seguinte, com rendimento e base (Modified Dietz)."""

    start: date
    end: date
    gain: Money
    base: Money  # valor no início + fluxos ponderados pelos dias até o fim

    @property
    def pct(self) -> Decimal | None:
        if self.base.amount <= 0:
            return None
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            return self.gain.amount / self.base.amount * _HUNDRED


def valuation_periods(entries: Iterable[HoldingEntry], currency: Currency) -> list[ValuationPeriod]:
    """Períodos em que o rendimento é conhecido.

    Um período termina num saldo informado ou num resgate acima do valor (vencimento
    com juros) e começa no saldo anterior (ou no primeiro aporte). Encerramento sem
    valor e resgate que só zera, sem saldo antes, não dizem quanto rendeu: o período
    é descartado e o próximo começa no aporte seguinte.
    """
    periods: list[ValuationPeriod] = []
    start: date | None = None
    start_value = gained = Decimal(0)
    flows: list[tuple[date, Decimal]] = []
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for step in _steps(entries, currency):
            day = step.entry.entry_date
            if step.implicit:
                # Valor de partida abre um período; resgate sem capital conhecido não diz
                # quanto rendeu (o próximo período começa no aporte seguinte).
                opening = step.entry.kind is HoldingEntryKind.BALANCE
                start = day if opening else None
                start_value, gained, flows = step.value_after, Decimal(0), []
                continue
            if start is None:
                start, start_value, gained, flows = day, Decimal(0), Decimal(0), []
            flow = step.principal_flow
            if flow:
                flows.append((day, flow))
            gained += step.yield_delta
            kind = step.entry.kind
            measured = kind is HoldingEntryKind.BALANCE or step.yield_delta > 0
            if measured:
                periods.append(_period(start, day, start_value, flows, gained, currency))
            if measured or step.value_after == 0:
                # Novo período a partir daqui (ou do próximo aporte, se zerou).
                start = day if step.value_after > 0 else None
                start_value, gained, flows = step.value_after, Decimal(0), []
    return periods


def _period(  # noqa: PLR0917 - partes do período já calculadas
    start: date,
    end: date,
    start_value: Decimal,
    flows: list[tuple[date, Decimal]],
    gained: Decimal,
    currency: Currency,
) -> ValuationPeriod:
    span = Decimal((end - start).days)
    weighted = Decimal(0)
    for day, amount in flows:
        weight = Decimal((end - day).days) / span if span > 0 else Decimal(1)
        weighted += amount * weight
    return ValuationPeriod(
        start=start,
        end=end,
        gain=Money(gained, currency),
        base=Money(start_value + weighted, currency),
    )
