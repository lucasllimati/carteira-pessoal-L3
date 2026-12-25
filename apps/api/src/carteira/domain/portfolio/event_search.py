"""Eventos que faltam na carteira: o que as fontes públicas anunciaram e o ledger não tem.

- **Fontes** (ADR 0031): a B3 diz o tipo certo, mas só publica o mais recente de cada tipo; o
  histórico do Yahoo cobre os anos anteriores e chama tudo de "split". No mesmo evento
  (`merge`) vale o tipo da B3 e a data-ex do Yahoo, que já conta os feriados.
- **Tipo pelo fator**, quando só o Yahoo tem o evento: menos de 1 é grupamento; número
  inteiro é desdobro; o resto (5%, 10%) é tratado como bonificação e sai com `sure=False`,
  para a pessoa conferir (a bonificação tem custo por ação, o desdobro não).
- **Em dólar** só entram fatores inteiros (2:1, 1:8) e 3:2, como desdobro ou grupamento: os
  outros costumam ser cisões, que o Yahoo ajusta como se fossem "split".
- **Já lançado:** um desdobro ou bonificação (ou um grupamento, para o grupamento) do ativo
  entre 7 dias antes e 45 depois da data-ex. Cada lançamento cobre um evento só.
- **Quantidade:** a posição na véspera da data-ex vezes o fator, contando os eventos
  propostos antes. Em reais, só as ações inteiras: a B3 leiloa a sobra e paga em dinheiro.
  Em dólar a fração fica: a corretora de lá guarda. `exact` leva a conta inteira. No
  grupamento é a nova quantidade total, como no extrato.
- **No mesmo dia**, cada evento conta sobre o que o anterior deixou, na ordem do motor de
  posição. Um grupamento e um desdobro que se anulam (50 viram 1 e 1 vira 50, para acabar
  com as frações) não viram proposta para quem não tinha fração.

A conta usa `Fraction`: 1/3 em `Decimal` perderia uma ação no arredondamento.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from fractions import Fraction
from itertools import groupby
from math import floor

from carteira.domain.ledger import CorporateEvent, CorporateEventKind, LedgerEntry, Trade
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency
from carteira.domain.portfolio.position import quantities_at

SAME_EVENT = timedelta(days=7)
CREDIT_DELAY = timedelta(days=45)
_SATURDAY = 5
_HALF_MORE = Fraction(3, 2)
_PLACES = Decimal("1e-10")
_INCREASES = frozenset({CorporateEventKind.SPLIT, CorporateEventKind.BONUS})
# A ordem do motor de posição para os eventos da mesma data (`position.py`).
_DAY_ORDER = (CorporateEventKind.REVERSE_SPLIT, CorporateEventKind.SPLIT, CorporateEventKind.BONUS)


@dataclass(frozen=True, slots=True)
class PublicEvent:
    """Desdobro, grupamento ou bonificação anunciado: cada ação vira `ratio` ações."""

    ticker: str
    ex_date: date
    ratio: Fraction
    kind: CorporateEventKind
    sure: bool  # a fonte diz o tipo (B3); senão ele é um palpite pelo fator


@dataclass(frozen=True, slots=True)
class MissingEvent:
    event: PublicEvent
    currency: Currency
    held: Decimal  # posição na véspera da data-ex, depois dos outros eventos do mesmo dia
    quantity: Decimal  # o que lançar (em reais, ações inteiras)
    exact: Decimal  # a conta com a fração


def ex_after(com_date: date) -> date:
    """O primeiro dia de semana depois da data com (a B3 não publica a data-ex)."""
    day = com_date + timedelta(days=1)
    while day.weekday() >= _SATURDAY:
        day += timedelta(days=1)
    return day


def from_ratio(
    ticker: str, ex_date: date, ratio: Fraction, currency: Currency
) -> PublicEvent | None:
    """Evento só com o fator (Yahoo); `None` quando não dá para dizer que é um evento."""
    if ratio <= 0 or ratio == 1:
        return None
    whole = ratio.denominator == 1 or ratio.numerator == 1
    if currency is not Currency.BRL and not whole and ratio != _HALF_MORE:
        return None
    if ratio < 1:
        kind = CorporateEventKind.REVERSE_SPLIT
    elif whole or currency is not Currency.BRL:
        kind = CorporateEventKind.SPLIT
    else:
        kind = CorporateEventKind.BONUS
    return PublicEvent(ticker, ex_date, ratio, kind, sure=False)


def grows(kind: CorporateEventKind) -> bool:
    """Desdobro e bonificação dão ações; o grupamento reduz."""
    return kind in _INCREASES


def merge(official: Iterable[PublicEvent], history: Iterable[PublicEvent]) -> list[PublicEvent]:
    """As duas fontes sem repetir: o mesmo evento fica com o tipo da oficial."""
    found = list(official)
    for event in history:
        for index, known in enumerate(found):
            if (
                known.ticker == event.ticker
                and same_direction(known.kind, event.kind)
                and abs(known.ex_date - event.ex_date) <= SAME_EVENT
            ):
                if known.sure and not event.sure:
                    found[index] = replace(known, ex_date=event.ex_date)
                break
        else:
            found.append(event)
    return sorted(found, key=lambda e: (e.ticker, e.ex_date))


def same_event(ex_date: date, recorded: date) -> bool:
    """O lançamento do dia `recorded` pode ser o evento desta data-ex: o extrato usa o dia
    do crédito, alguns dias depois."""
    return ex_date - SAME_EVENT <= recorded <= ex_date + CREDIT_DELAY


def same_direction(first: CorporateEventKind, second: CorporateEventKind) -> bool:
    """Os dois aumentam (desdobro, bonificação) ou os dois reduzem a posição (grupamento);
    a subscrição só combina com ela mesma (tem dinheiro novo), e a amortização também (não
    muda a quantidade)."""
    if {CorporateEventKind.SUBSCRIPTION, CorporateEventKind.AMORTIZATION} & {first, second}:
        return first is second
    return grows(first) == grows(second)


def _matched(
    events: Sequence[PublicEvent], recorded: Sequence[CorporateEvent]
) -> list[tuple[PublicEvent, CorporateEvent | None]]:
    """Cada evento anunciado com o lançamento dele; `None` = falta."""
    free = list(recorded)
    pairs: list[tuple[PublicEvent, CorporateEvent | None]] = []
    for event in events:
        near = [
            entry
            for entry in free
            if same_direction(entry.kind, event.kind)
            and same_event(event.ex_date, entry.event_date)
        ]
        entry = min(near, key=lambda e: abs(e.event_date - event.ex_date), default=None)
        if entry is not None:
            free.remove(entry)
        pairs.append((event, entry))
    return pairs


def _amounts(event: PublicEvent, held: Decimal, currency: Currency) -> tuple[Decimal, Decimal]:
    """(o que lançar, conta exata) que o evento dá a quem tinha `held`."""
    factor = event.ratio - 1 if grows(event.kind) else event.ratio
    whole = Fraction(held) * factor
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        plain = Decimal(whole.numerator) / Decimal(whole.denominator)
        exact = plain.quantize(_PLACES, rounding=ROUND_HALF_EVEN)
    return (Decimal(floor(whole)) if currency is Currency.BRL else exact), exact


def _of_day(
    todays: Iterable[tuple[PublicEvent, CorporateEvent | None]],
    before: Decimal,
    currency: Currency,
) -> list[MissingEvent]:
    """Os que faltam num dia, cada um sobre o que o anterior deixou."""
    held = before
    found: list[MissingEvent] = []
    any_recorded = False
    for event, entry in sorted(todays, key=lambda pair: _DAY_ORDER.index(pair[0].kind)):
        quantity, exact = _amounts(event, held, currency)
        if entry is not None:
            any_recorded = True
            quantity = entry.quantity
        elif quantity > 0:
            found.append(MissingEvent(event, currency, held, quantity, exact))
        if quantity > 0:  # zero: sem posição, ou o evento não chega a uma ação inteira
            held = held + quantity if grows(event.kind) else quantity
    # Grupamento e desdobro que se anulam: nada a lançar para quem não tinha fração.
    return [] if held == before and not any_recorded else found


def missing_events(
    entries: Iterable[LedgerEntry],
    events: Iterable[PublicEvent],
    currencies: Mapping[str, Currency],
    *,
    today: date,
) -> list[MissingEvent]:
    """Os eventos com data-ex até hoje que mudariam a posição e não estão no ledger, do mais
    antigo para o mais novo em cada ativo."""
    by_ticker: dict[str, list[PublicEvent]] = {}
    for event in sorted(events, key=lambda e: e.ex_date):
        if event.ex_date <= today and event.ticker in currencies:
            by_ticker.setdefault(event.ticker, []).append(event)
    ledger: dict[str, list[LedgerEntry]] = {}
    for entry in entries:
        if entry.ticker in by_ticker:
            ledger.setdefault(entry.ticker, []).append(entry)
    found: list[MissingEvent] = []
    for ticker in sorted(by_ticker):
        mine = ledger.get(ticker, [])
        recorded = [entry for entry in mine if isinstance(entry, CorporateEvent)]
        currency = currencies[ticker]
        pairs = _matched(by_ticker[ticker], recorded)
        for day, todays in groupby(pairs, key=lambda pair: pair[0].ex_date):
            eve = day - timedelta(days=1)
            before = quantities_at(mine, [(ticker, eve)]).get((ticker, eve), Decimal(0))
            missing = _of_day(todays, before, currency)
            found += missing
            # O próximo evento conta com estes (as ações novas também rendem).
            mine += [
                CorporateEvent(day, ticker, item.event.kind, item.quantity, currency)
                for item in missing
            ]
    return found


def ledger_currencies(entries: Iterable[LedgerEntry]) -> dict[str, Currency]:
    """A moeda de cada ativo, pelo primeiro lançamento dele."""
    found: dict[str, Currency] = {}
    for entry in entries:
        if isinstance(entry, Trade):
            found.setdefault(entry.ticker, entry.unit_price.currency)
        elif isinstance(entry, CorporateEvent):
            found.setdefault(entry.ticker, entry.currency)
    return found
