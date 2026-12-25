"""Histórico de um ativo: tudo o que a carteira considera dele, em ordem, para a pessoa
entender a posição e achar o lançamento errado.

- Compras, vendas e eventos (desdobro, subscrição, amortização etc.) na ordem em
  que a posição é calculada, cada um com a quantidade e o preço médio logo depois dele; a
  venda traz o resultado.
- Proventos no dia do pagamento, com a quantidade que o extrato pagou ao lado da que a
  carteira tinha na data com (ou, sem ela, no pagamento).
Cada linha leva a referência (`ref`) que quem chamou deu à entrada, para corrigir.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from enum import StrEnum

from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, LedgerEntry, Trade, TradeSide
from carteira.domain.money import Money
from carteira.domain.portfolio.position import quantities_at, replay_with_positions


class StepKind(StrEnum):
    BUY = "buy"
    SELL = "sell"
    SPLIT = "split"
    REVERSE_SPLIT = "reverse_split"
    BONUS = "bonus"
    SUBSCRIPTION = "subscription"
    AMORTIZATION = "amortization"
    INCOME = "income"


@dataclass(frozen=True, slots=True)
class HistoryRow:
    day: date
    kind: StepKind
    ref: str
    quantity: Decimal  # negociada, recebida no evento ou paga no provento
    held: Decimal  # posição depois do passo; no provento, a da data comparada
    unit_price: Money | None = None  # preço, custo por ação do evento ou valor por cota
    amount: Money | None = None  # valor bruto da negociação ou valor do provento
    fees: Money | None = None
    average: Money | None = None  # preço médio depois do passo (sem posição, nenhum)
    result: Money | None = None  # venda: resultado realizado
    cost_pending: bool = False  # posição com custo a informar ou venda de resultado incompleto
    income_kind: str | None = None
    held_on: date | None = None  # provento: o dia da quantidade comparada
    code: str | None = None  # provento de um código ligado (recibo HGLG13 no HGLG11)


def asset_history(
    ledger: Sequence[tuple[str, LedgerEntry]],
    income: Sequence[tuple[str, IncomeEvent]],
    ticker: str,
) -> list[HistoryRow]:
    mine = [(ref, entry) for ref, entry in ledger if entry.ticker == ticker]
    refs = {id(entry): ref for ref, entry in mine}
    rows: list[tuple[date, int, HistoryRow]] = []
    for order, (step, position) in enumerate(replay_with_positions(e for _, e in mine)):
        entry = step.entry
        held = position.quantity if position is not None else Decimal(0)
        average = position.average_cost if position is not None else None
        pending = position.cost_pending if position is not None else False
        ref = refs[id(entry)]
        if isinstance(entry, Trade):
            result = None
            if entry.side is TradeSide.SELL and step.sales:
                result = sum((sale.profit for sale in step.sales[1:]), step.sales[0].profit)
            row = HistoryRow(
                entry.trade_date,
                StepKind.BUY if entry.side is TradeSide.BUY else StepKind.SELL,
                ref,
                entry.quantity,
                held,
                unit_price=entry.unit_price,
                amount=entry.gross_value,
                fees=entry.fees,
                average=average,
                result=result,
                cost_pending=pending or any(sale.cost_pending for sale in step.sales),
            )
            rows.append((entry.trade_date, order, row))
        elif isinstance(entry, CorporateEvent):
            row = HistoryRow(
                entry.event_date,
                _EVENT_KINDS[entry.kind],
                ref,
                entry.quantity,
                held,
                unit_price=entry.unit_cost,
                amount=entry.unit_cost * entry.quantity
                if entry.kind is CorporateEventKind.AMORTIZATION and entry.unit_cost is not None
                else None,
                average=average,
                cost_pending=pending,
            )
            rows.append((entry.event_date, order, row))
    rows.extend(_income_rows(mine, income, ticker, len(rows)))
    rows.sort(key=lambda item: (item[0], item[1]))
    return [row for _, _, row in rows]


_EVENT_KINDS = {
    CorporateEventKind.SPLIT: StepKind.SPLIT,
    CorporateEventKind.REVERSE_SPLIT: StepKind.REVERSE_SPLIT,
    CorporateEventKind.BONUS: StepKind.BONUS,
    CorporateEventKind.SUBSCRIPTION: StepKind.SUBSCRIPTION,
    CorporateEventKind.AMORTIZATION: StepKind.AMORTIZATION,
}


def _income_rows(
    ledger: Sequence[tuple[str, LedgerEntry]],
    income: Sequence[tuple[str, IncomeEvent]],
    ticker: str,
    after: int,
) -> list[tuple[date, int, HistoryRow]]:
    """Os proventos, depois dos lançamentos do mesmo dia (`after` desempata)."""
    mine = [(ref, event) for ref, event in income if event.ticker == ticker]
    days = {(ticker, event.ex_date or event.pay_date) for _, event in mine}
    quantities = quantities_at([entry for _, entry in ledger], days)
    found: list[tuple[date, int, HistoryRow]] = []
    for order, (ref, event) in enumerate(mine, start=after):
        day = event.ex_date or event.pay_date
        row = HistoryRow(
            event.pay_date,
            StepKind.INCOME,
            ref,
            event.quantity if event.quantity is not None else Decimal(0),
            quantities.get((ticker, day), Decimal(0)),
            unit_price=None
            if event.per_share is None
            else Money(event.per_share, event.amount.currency),
            amount=event.amount,
            income_kind=event.kind.value,
            held_on=day,
        )
        found.append((event.pay_date, order, row))
    return found
