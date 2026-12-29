"""Os proventos passados refeitos com as cotas de hoje (D12).

Quem comprou no meio do ano recebeu, nos primeiros meses, por menos cotas do que tem agora;
quem vendeu parte, por mais. Para dizer quanto a carteira **de hoje** rende (DY e YoC), cada
pagamento vira:

    valor de hoje = valor recebido x cotas de hoje ÷ cotas que receberam

- Só proventos que se repetem (`RECURRING_INCOME`): "outro" não projeta nada.
- Um mesmo pagamento (data, tipo e data com) pode vir em uma linha por corretora: valores e
  cotas são somados antes de dividir.
- Cotas que receberam: as informadas no provento; sem elas, as do ledger na data com (ou no
  pagamento, sem data com). Sem nenhuma das duas, o valor recebido fica como está.
- Desdobro e grupamento depois do pagamento ajustam as cotas de antes: 100 que viraram 200
  não dobram a renda. Bonificação conta como cota nova.
- Ativo que não está mais na carteira fica como recebido; quem usa decide se ele conta.
"""

from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal, localcontext

from carteira.domain.income import RECURRING_INCOME, IncomeEvent, per_share_amount
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, LedgerEntry, Split
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.position import quantities_at

_DAY = timedelta(days=1)
_RATIO_KINDS = frozenset({CorporateEventKind.SPLIT, CorporateEventKind.REVERSE_SPLIT})


@dataclass(frozen=True, slots=True)
class _Ratio:
    """Quantas cotas de hoje vale uma de antes de `day`."""

    day: date
    factor: Decimal


def _basis(event: IncomeEvent) -> date:
    return event.ex_date or event.pay_date


def _ratios(
    entries: Sequence[LedgerEntry], held: Mapping[tuple[str, date], Decimal]
) -> dict[str, list[_Ratio]]:
    found: dict[str, list[_Ratio]] = defaultdict(list)
    for entry in entries:
        if isinstance(entry, Split):
            factor = Decimal(entry.to_quantity) / Decimal(entry.from_quantity)
            found[entry.ticker].append(_Ratio(entry.ex_date, factor))
        elif isinstance(entry, CorporateEvent) and entry.kind in _RATIO_KINDS:
            before = held.get((entry.ticker, entry.event_date - _DAY))
            if before is None:
                continue
            after = (
                before + entry.quantity
                if entry.kind is CorporateEventKind.SPLIT
                else entry.quantity
            )
            found[entry.ticker].append(_Ratio(entry.event_date, after / before))
    return found


def _payments(events: Iterable[IncomeEvent]) -> dict[tuple[object, ...], list[IncomeEvent]]:
    """Um pagamento pode vir em uma linha por corretora: mesma data, tipo e data com."""
    found: defaultdict[tuple[object, ...], list[IncomeEvent]] = defaultdict(list)
    for event in events:
        key = (event.ticker, event.amount.currency, event.pay_date, event.kind, event.ex_date)
        found[key].append(event)
    return found


class _Units:
    """Quantas cotas, na medida de hoje, receberam cada pagamento ou havia numa data."""

    def __init__(
        self,
        entries: Iterable[LedgerEntry],
        payments: Iterable[list[IncomeEvent]] = (),
        days: Iterable[tuple[str, date]] = (),
    ) -> None:
        entries = list(entries)
        wanted = {(lines[0].ticker, _basis(lines[0])) for lines in payments} | set(days)
        wanted |= {
            (e.ticker, e.event_date - _DAY)
            for e in entries
            if isinstance(e, CorporateEvent) and e.kind in _RATIO_KINDS
        }
        self._held = quantities_at(entries, wanted)
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            self._ratios = _ratios(entries, self._held)

    def received(self, lines: list[IncomeEvent]) -> Decimal:
        """As informadas no provento; sem elas, as do ledger. Zero = não dá para saber."""
        first, quantities = lines[0], [line.quantity for line in lines]
        if all(q is not None for q in quantities):
            then = sum((q for q in quantities if q is not None), Decimal(0))
        else:
            then = self._held.get((first.ticker, _basis(first)), Decimal(0))
        return self._today(first.ticker, _basis(first), then)

    def held(self, ticker: str, day: date) -> Decimal:
        return self._today(ticker, day, self._held.get((ticker, day), Decimal(0)))

    def _today(self, ticker: str, day: date, quantity: Decimal) -> Decimal:
        for ratio in self._ratios.get(ticker, ()):
            if ratio.day > day:
                quantity *= ratio.factor
        return quantity


def held_units(
    entries: Iterable[LedgerEntry], days: Collection[tuple[str, date]]
) -> dict[tuple[str, date], Decimal]:
    """Cotas no fim de cada data, na medida de hoje (100 antes de um desdobro de 1 para 2 são
    200); ausente = sem posição."""
    units = _Units(entries, days=days)
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        found = {(ticker, day): units.held(ticker, day) for ticker, day in days}
    return {key: quantity for key, quantity in found.items() if quantity > 0}


def per_unit(events: Sequence[IncomeEvent], entries: Iterable[LedgerEntry]) -> list[Decimal | None]:
    """Quanto cada linha pagou por cota, líquido e em cotas de hoje, na ordem de `events`; somar
    as linhas do mesmo pagamento dá o total por cota dele. `None` = cotas desconhecidas."""
    payments = _payments(events)
    units = _Units(entries, payments.values())
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        totals = {key: units.received(lines) for key, lines in payments.items()}
        return [
            event.amount.amount / then if then > 0 else None
            for event in events
            for then in [
                totals[
                    (event.ticker, event.amount.currency, event.pay_date, event.kind, event.ex_date)
                ]
            ]
        ]


def at_today_shares(
    events: Iterable[IncomeEvent], entries: Iterable[LedgerEntry], now: Mapping[str, Decimal]
) -> list[IncomeEvent]:
    """Os proventos recorrentes, um por pagamento, pelas cotas de hoje (`now`)."""
    payments = _payments(event for event in events if event.kind in RECURRING_INCOME)
    units = _Units(entries, payments.values())
    result: list[IncomeEvent] = []
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        for lines in payments.values():
            first = lines[0]
            then = units.received(lines)
            if first.ticker not in now or then <= 0:
                result.extend(lines)
                continue
            total = sum((line.amount.amount for line in lines), Decimal(0))
            amount = per_share_amount(total / then, now[first.ticker])
            if amount > 0:
                currency: Currency = first.amount.currency
                result.append(
                    replace(
                        first,
                        amount=Money(amount, currency),
                        quantity=now[first.ticker],
                        per_share=None,
                        gross=None,
                    )
                )
    return result
