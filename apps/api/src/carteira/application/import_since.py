"""Importar só a partir de uma data: o que vem antes, no arquivo, fica de fora."""

from collections.abc import Callable
from dataclasses import replace
from datetime import date

from carteira.adapters.connectors.base import ParseResult


def cut_before(parsed: ParseResult, since: date) -> tuple[ParseResult, int]:
    """O arquivo sem as linhas de antes de `since` (o próprio dia entra) e quantas saíram.

    A data é a que o arquivo traz: pregão na Negociação e no CSV; liquidação, evento ou
    pagamento no extrato. Erros de linha e linhas ignoradas de propósito seguem como estão,
    porque o leitor não informa a data delas. Cortar não muda a chave de quem fica: a ordem
    na `dedupe_key` só conta linhas iguais, que têm todas a mesma data.
    """
    trades = [trade.trade_date >= since for trade in parsed.trades]
    events = [event.event_date >= since for event in parsed.events]
    income = _keep(parsed.income, lambda item: item.pay_date >= since)
    fixed_income = _keep(parsed.fixed_income, lambda item: item.entry.entry_date >= since)
    rights = _keep(parsed.rights, lambda item: item.day >= since)
    loans = _keep(parsed.loans, lambda item: item.day >= since)
    older = (
        trades.count(False)
        + events.count(False)
        + (len(parsed.income) - len(income))
        + (len(parsed.fixed_income) - len(fixed_income))
        + (len(parsed.rights) - len(rights))
    )
    return (
        replace(
            parsed,
            trades=_pick(parsed.trades, trades),
            trade_lines=_pick(parsed.trade_lines, trades),
            events=_pick(parsed.events, events),
            event_lines=_pick(parsed.event_lines, events),
            income=income,
            fixed_income=fixed_income,
            rights=rights,
            loans=loans,
        ),
        older,
    )


def _keep[T](items: list[T], wanted: Callable[[T], bool]) -> list[T]:
    return [item for item in items if wanted(item)]


def _pick[T](items: list[T], kept: list[bool]) -> list[T]:
    """Os itens que ficam. O número da linha é opcional no leitor: a lista pode vir vazia."""
    return [item for item, keep in zip(items, kept, strict=False) if keep]
