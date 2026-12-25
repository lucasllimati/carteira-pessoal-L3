"""Os proventos passados refeitos com as cotas de hoje (D12).

Quem comprou no meio do ano recebeu, nos primeiros meses, por menos cotas do que tem agora;
quem vendeu parte, por mais. Para dizer quanto a carteira **de hoje** rende (DY, YoC e a
projeção "se repetir"), cada pagamento vira:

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
from collections.abc import Iterable, Mapping, Sequence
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


def at_today_shares(
    events: Iterable[IncomeEvent], entries: Iterable[LedgerEntry], now: Mapping[str, Decimal]
) -> list[IncomeEvent]:
    """Os proventos recorrentes, um por pagamento, pelas cotas de hoje (`now`)."""
    entries = list(entries)
    payments: defaultdict[tuple[object, ...], list[IncomeEvent]] = defaultdict(list)
    for event in events:
        if event.kind in RECURRING_INCOME:
            key = (event.ticker, event.amount.currency, event.pay_date, event.kind, event.ex_date)
            payments[key].append(event)
    wanted = {(lines[0].ticker, _basis(lines[0])) for lines in payments.values()}
    wanted |= {
        (e.ticker, e.event_date - _DAY)
        for e in entries
        if isinstance(e, CorporateEvent) and e.kind in _RATIO_KINDS
    }
    held = quantities_at(entries, wanted)
    result: list[IncomeEvent] = []
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        ratios = _ratios(entries, held)
        for lines in payments.values():
            first = lines[0]
            basis = _basis(first)
            quantities = [line.quantity for line in lines]
            then = (
                sum((q for q in quantities if q is not None), Decimal(0))
                if all(q is not None for q in quantities)
                else held.get((first.ticker, basis), Decimal(0))
            )
            if first.ticker not in now or then <= 0:
                result.extend(lines)
                continue
            for ratio in ratios.get(first.ticker, ()):
                if ratio.day > basis:
                    then *= ratio.factor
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
