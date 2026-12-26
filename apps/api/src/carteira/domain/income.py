"""Proventos recebidos (dividendos, JCP, rendimentos de FII) e suas agregações.

O valor guardado é o **recebido**, como informado pela fonte (extrato da B3 ou a
pessoa). O domínio não calcula IR de JCP nem converte moeda: reais e dólares somam
separados. "Últimos 12 meses" são os 12 meses do calendário terminando no mês atual.

**Recebido** é o que tem pagamento até hoje; o que ainda vai cair (anunciado ou estimado
com data futura) fica fora dos totais e aparece como "a receber". O estimado com a data já
passada entra no recebido, e o resumo diz quanto dele ainda é estimativa (`estimated_*`).

**Média por mês**: os 12 meses fechados divididos pelos meses com histórico, isto é, os
fechados desde o primeiro provento daquela moeda (no máximo 12). Quem começou há cinco meses
divide por 5, e não por 12.

**Por cota** (ADR 0023): o lançado à mão pode guardar o valor por cota com a data com.
O total é por cota vezes a posição no fim da data com (`per_share_amount`) e é refeito
(`rescale`) sempre que o ledger do ativo muda, como o resto que vem do ledger.
"""

import uuid
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from enum import StrEnum

from carteira.domain.calendar import YearMonth
from carteira.domain.errors import InvalidTransactionError
from carteira.domain.ledger import normalize_ticker, require_business_date
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money

_HUNDRED = Decimal(100)
_WINDOW_MONTHS = 12


class IncomeKind(StrEnum):
    DIVIDEND = "dividendo"
    JCP = "jcp"
    FII_INCOME = "rendimento"
    OTHER = "outro"


# Proventos que se repetem: base da sugestão Bazin e do número mágico.
RECURRING_INCOME = frozenset({IncomeKind.DIVIDEND, IncomeKind.JCP, IncomeKind.FII_INCOME})


@dataclass(frozen=True, slots=True)
class IncomeEvent:
    pay_date: date
    ticker: str
    kind: IncomeKind
    amount: Money
    ex_date: date | None = None
    quantity: Decimal | None = None
    per_share: Decimal | None = None  # lançado por cota: o total acompanha a posição
    # Bruto antes do imposto retido no exterior (só lançado à mão, em dólar): `amount`
    # é o que caiu na conta. `None` = não informado (Lei 14.754/2023, art. 4º).
    gross: Money | None = None
    # Reembolso de ação alugada: quem pagou foi o tomador, não a empresa (Lei 15.265/2025,
    # art. 20, já líquido). Conta na renda, mas não vai nas linhas do IRPF.
    reimbursement: bool = False

    def __post_init__(self) -> None:
        require_business_date(self.pay_date, "Data de pagamento")
        object.__setattr__(self, "ticker", normalize_ticker(self.ticker))
        try:
            object.__setattr__(self, "kind", IncomeKind(self.kind))
        except ValueError:
            raise InvalidTransactionError("Tipo de provento desconhecido.") from None
        if self.amount.amount <= 0:
            raise InvalidTransactionError("Valor do provento deve ser positivo.")
        if self.ex_date is not None:
            require_business_date(self.ex_date, "Data com")
            if self.ex_date > self.pay_date:
                raise InvalidTransactionError("A data com não pode ser depois do pagamento.")
        if self.quantity is not None and (not self.quantity.is_finite() or self.quantity <= 0):
            raise InvalidTransactionError("Quantidade do provento deve ser positiva.")
        if self.per_share is not None:
            if not self.per_share.is_finite() or self.per_share <= 0:
                raise InvalidTransactionError("Valor por cota deve ser positivo.")
            if self.ex_date is None:
                raise InvalidTransactionError("Provento por cota precisa da data com.")
            if self.quantity is None:
                raise InvalidTransactionError("Provento por cota precisa da quantidade.")
        if self.gross is not None and (
            self.gross.currency != self.amount.currency or self.gross.amount < self.amount.amount
        ):
            raise InvalidTransactionError("O bruto não pode ser menor que o valor recebido.")


@dataclass(frozen=True, slots=True)
class IncomeSummary:
    currency: Currency
    total: Money
    last_12_months: Money
    monthly_average: Money
    average_months: int  # quantos meses fechados entram na média (0 a 12)
    this_month: Money
    previous_month: Money
    upcoming: Money  # pagamento depois de hoje: ainda não recebido
    # Quanto do recebido é estimativa (anúncio da B3 ou histórico do Yahoo), sem extrato.
    estimated_total: Money
    estimated_12_months: Money
    estimated_this_month: Money


def income_by_month(events: Iterable[IncomeEvent]) -> dict[tuple[YearMonth, Currency], Money]:
    totals: dict[tuple[YearMonth, Currency], Money] = {}
    for event in events:
        key = (YearMonth.from_date(event.pay_date), event.amount.currency)
        totals[key] = totals.get(key, Money.zero(event.amount.currency)) + event.amount
    return totals


def income_by_ticker(
    events: Iterable[IncomeEvent], since: date | None = None, before: date | None = None
) -> dict[tuple[str, Currency], Money]:
    totals: dict[tuple[str, Currency], Money] = {}
    for event in events:
        if since is not None and event.pay_date < since:
            continue
        if before is not None and event.pay_date >= before:
            continue
        key = (event.ticker, event.amount.currency)
        totals[key] = totals.get(key, Money.zero(event.amount.currency)) + event.amount
    return totals


def window_start(today: date) -> date:
    """Primeiro dia da janela dos 12 meses fechados (os 12 antes do mês de `today`)."""
    return YearMonth.from_date(today).shift(-_WINDOW_MONTHS).first_day()


def window_end(today: date) -> date:
    """Primeiro dia do mês em curso: a janela fechada vai até o dia anterior."""
    return YearMonth.from_date(today).first_day()


@dataclass(slots=True)
class _Sums:
    """O recebido de uma moeda, somado por período."""

    total: Money
    window: Money
    this: Money
    previous: Money
    upcoming: Money
    first: YearMonth | None = None  # o mês do primeiro provento que já caiu

    @classmethod
    def empty(cls, currency: Currency) -> "_Sums":
        zero = Money.zero(currency)
        return cls(total=zero, window=zero, this=zero, previous=zero, upcoming=zero)

    def add(self, event: IncomeEvent, today: date) -> None:
        if event.pay_date > today:
            self.upcoming += event.amount
            return
        month, current = YearMonth.from_date(event.pay_date), YearMonth.from_date(today)
        self.first = month if self.first is None else min(self.first, month)
        self.total += event.amount
        if month == current:
            self.this += event.amount
        elif month >= current.shift(-_WINDOW_MONTHS):
            self.window += event.amount
        if month == current.previous():
            self.previous += event.amount


def _sums(events: Iterable[IncomeEvent], today: date) -> dict[Currency, _Sums]:
    found: dict[Currency, _Sums] = {}
    for event in events:
        currency = event.amount.currency
        found.setdefault(currency, _Sums.empty(currency)).add(event, today)
    return found


def _months_with_history(first: YearMonth | None, today: date) -> int:
    """Os meses fechados desde `first` (incluído) até o anterior ao de hoje, no máximo 12."""
    if first is None:
        return 0
    current = YearMonth.from_date(today)
    closed = (current.year - first.year) * 12 + current.month - first.month
    return min(closed, _WINDOW_MONTHS)


def income_summary(
    recorded: Iterable[IncomeEvent], today: date, *, estimated: Iterable[IncomeEvent] = ()
) -> dict[Currency, IncomeSummary]:
    """Os indicadores por moeda, com o registrado e o estimado juntos, e quanto é estimado."""
    estimated = list(estimated)
    guesses = _sums(estimated, today)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        summaries: dict[Currency, IncomeSummary] = {}
        for currency, sums in _sums([*recorded, *estimated], today).items():
            months = _months_with_history(sums.first, today)
            zero = Money.zero(currency)
            guess = guesses.get(currency)
            summaries[currency] = IncomeSummary(
                currency=currency,
                total=sums.total,
                last_12_months=sums.window,
                monthly_average=Money(sums.window.amount / months, currency) if months else zero,
                average_months=months,
                this_month=sums.this,
                previous_month=sums.previous,
                upcoming=sums.upcoming,
                estimated_total=guess.total if guess else zero,
                estimated_12_months=guess.window if guess else zero,
                estimated_this_month=guess.this if guess else zero,
            )
        return summaries


def yield_on_cost(income: Money, cost: Money) -> Decimal | None:
    """Proventos / custo da posição x 100. Sem custo positivo, não há yield."""
    if income.currency != cost.currency or cost.amount <= 0:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return income.amount / cost.amount * _HUNDRED


@dataclass(frozen=True, slots=True)
class OutlookMonth:
    month: YearMonth
    recorded: Money  # real (manual ou do arquivo) com pagamento nesse mês
    estimated: Money  # estimado pela posição na data com que já passou (anúncio da B3)
    announced: Money  # anúncio com a data com por vir, pela quantidade de hoje
    expected: Money  # por ativo, o maior entre a soma dos três e o do mesmo mês no último ano


type _Key = tuple[Currency, str, YearMonth]


def _upcoming(
    events: Iterable[IncomeEvent], today: date, currencies: set[Currency]
) -> dict[_Key, Decimal]:
    found: dict[_Key, Decimal] = defaultdict(Decimal)
    for item in events:
        if item.pay_date > today:
            currency = item.amount.currency
            currencies.add(currency)
            month = YearMonth.from_date(item.pay_date)
            found[(currency, item.ticker, month)] += item.amount.amount
    return found


def _sum(values: Iterable[Decimal]) -> Decimal:
    return sum(values, Decimal(0))


def income_outlook(
    events: Iterable[IncomeEvent],
    held: Collection[str],
    today: date,
    *,
    estimated: Iterable[IncomeEvent] = (),
    announced: Iterable[IncomeEvent] = (),
    repeat: Iterable[IncomeEvent] | None = None,
) -> dict[Currency, list[OutlookMonth]]:
    """Os próximos 12 meses, a partir do que vem, em três partes separadas: o **real**
    registrado (`events`, manual ou do arquivo), o **estimado** pela posição na data com
    (`estimated`) e o **anunciado** com a data com por vir (`announced`, pela quantidade
    de hoje). O esperado é, para cada ativo **ainda na carteira**, o maior entre a soma
    das três partes no mês e o que ele pagou no mesmo mês do calendário no último ano
    (real ou estimado). `repeat` é esse último ano já pelas cotas de hoje
    (`income_shares.at_today_shares`); sem ele, vale o recebido. É uma referência ("se
    repetir"), não uma promessa: não considera compras, vendas futuras nem mudança de
    política de distribuição. A soma das três partes é a ponta de baixo da faixa e o
    esperado, a de cima."""
    events, estimated = list(events), list(estimated)
    first = YearMonth.from_date(today).next()
    months = [first.shift(i) for i in range(_WINDOW_MONTHS)]
    year_ago = today.replace(year=today.year - 1, day=min(today.day, 28))
    currencies: set[Currency] = set()
    parts = (
        _upcoming(events, today, currencies),
        _upcoming(estimated, today, currencies),
        _upcoming(announced, today, currencies),
    )
    repeated: dict[tuple[Currency, str, int], Decimal] = defaultdict(Decimal)
    for item in [*events, *estimated]:
        currencies.add(item.amount.currency)
    for item in [*events, *estimated] if repeat is None else repeat:
        if year_ago < item.pay_date <= today and item.ticker in held:
            month = YearMonth.from_date(item.pay_date).month
            repeated[(item.amount.currency, item.ticker, month)] += item.amount.amount
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        result: dict[Currency, list[OutlookMonth]] = {}
        for currency in sorted(currencies, key=lambda c: c.value):
            keys = [*repeated, *(key for part in parts for key in part)]
            tickers = sorted({t for c, t, _ in keys if c is currency})
            rows = []
            for m in months:
                found = [
                    [part.get((currency, t, m), Decimal(0)) for part in parts] for t in tickers
                ]
                expected = _sum(
                    max(_sum(values), repeated.get((currency, t, m.month), Decimal(0)))
                    for t, values in zip(tickers, found, strict=True)
                )
                recorded, estimated_sum, announced_sum = (
                    Money(_sum(values[i] for values in found), currency) for i in range(len(parts))
                )
                rows.append(
                    OutlookMonth(
                        m, recorded, estimated_sum, announced_sum, Money(expected, currency)
                    )
                )
            result[currency] = rows
    return result


_CENT = Decimal("0.01")


def per_share_amount(per_share: Decimal, quantity: Decimal) -> Decimal:
    """Total de um provento por cota: por cota vezes a quantidade, em centavos (meio para o par)."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return (per_share * quantity).quantize(_CENT, rounding=ROUND_HALF_EVEN)


@dataclass(frozen=True, slots=True)
class PerShareRow:
    """Um provento por cota como está gravado."""

    id: uuid.UUID
    ticker: str
    ex_date: date
    per_share: Decimal
    quantity: Decimal
    amount: Decimal
    withheld_rate: Decimal = Decimal(0)  # retido no exterior (só no estimado em dólar)


@dataclass(frozen=True, slots=True)
class Rescaled:
    id: uuid.UUID
    quantity: Decimal
    amount: Decimal  # líquido do retido no exterior
    gross: Decimal | None = None  # só quando há retenção


@dataclass(frozen=True, slots=True)
class RescalePlan:
    changes: list[Rescaled]
    without_position: list[uuid.UUID]  # sem cotas na data com: ficam como estão


def net_of(gross: Decimal, rate: Decimal) -> Decimal:
    """O que sobra do bruto depois do imposto retido (retido em centavos, HALF_EVEN)."""
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return gross - (gross * rate).quantize(Decimal("0.01"), rounding=ROUND_HALF_EVEN)


def rescale(rows: Sequence[PerShareRow], held: Mapping[tuple[str, date], Decimal]) -> RescalePlan:
    """O que muda nos proventos por cota com a posição de hoje do ledger.

    `held` é a quantidade no fim da data com, por ativo e data (ausente = zero). Sem
    cotas, ou com um total que arredonda a zero centavo, a linha fica como está e é
    devolvida em `without_position`: o valor não pode ser zero e apagar o que a pessoa
    lançou seria pior que avisar.
    """
    changes: list[Rescaled] = []
    without: list[uuid.UUID] = []
    for row in rows:
        quantity = held.get((row.ticker, row.ex_date), Decimal(0))
        if quantity <= 0:
            without.append(row.id)
            continue
        gross = per_share_amount(row.per_share, quantity)
        amount = net_of(gross, row.withheld_rate)
        if amount <= 0:
            without.append(row.id)
            continue
        if quantity != row.quantity or amount != row.amount:
            changes.append(Rescaled(row.id, quantity, amount, gross if row.withheld_rate else None))
    return RescalePlan(changes, without)
