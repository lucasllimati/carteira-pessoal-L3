"""Mês com extrato incompleto (D18): quais contas importadas não cobrem o mês inteiro.

O arquivo do banco não diz com certeza o período dele, então a cobertura é deduzida e a tela
fala em "pode faltar". Vale só para conta com lançamento importado (a que é toda digitada não
tem extrato). Num mês fechado, falta extrato quando:

- **começa tarde:** o primeiro lançamento importado cai no mês, mais de `GRACE` dias depois
  do dia 1;
- **acaba cedo:** a cobertura (o último lançamento importado ou a data do saldo informado pelo
  banco, o que for depois) termina antes dos `GRACE` últimos dias do mês, ou em mês anterior;
- **buraco:** nenhum lançamento no mês, com movimento no mês anterior e no seguinte.

As médias não mudam: o mês só fica marcado.
"""

import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta

from carteira.domain.calendar import YearMonth

GRACE = timedelta(days=5)  # fim de semana, feriado ou uns dias sem gastar


@dataclass(frozen=True, slots=True)
class ImportedMonth:
    """O que foi importado numa conta num mês: do primeiro ao último lançamento."""

    account_id: uuid.UUID
    first: date
    last: date


def incomplete_months(
    imported: Iterable[ImportedMonth],
    informed: Mapping[uuid.UUID, date | None],
    months: Iterable[YearMonth],
    today: date,
) -> dict[YearMonth, list[uuid.UUID]]:
    """Mês fechado → contas sem o extrato inteiro. `informed`: as contas que valem (as
    abertas) e a data do saldo que o banco informou em cada uma."""
    spans: dict[uuid.UUID, dict[YearMonth, ImportedMonth]] = {}
    for item in imported:
        if item.account_id in informed:
            spans.setdefault(item.account_id, {})[YearMonth.from_date(item.first)] = item
    closed = sorted(m for m in set(months) if m < YearMonth.from_date(today))
    result: dict[YearMonth, list[uuid.UUID]] = {}
    for account_id, moved in spans.items():
        begin = min(item.first for item in moved.values())
        end = max(*(item.last for item in moved.values()), informed[account_id] or date.min)
        for month in closed:
            if month.last_day() < begin:
                continue
            late = begin > month.first_day() + GRACE
            early = end < month.last_day() - GRACE
            hole = month not in moved and month.shift(-1) in moved and month.shift(1) in moved
            if late or early or hole:
                result.setdefault(month, []).append(account_id)
    return {month: result[month] for month in sorted(result)}
