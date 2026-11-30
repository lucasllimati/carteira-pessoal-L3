"""Cartão de crédito (F2): em que fatura cai uma compra, quando vence e as parcelas que
ainda vêm.

- **Fatura:** a compra feita antes do dia do fechamento entra na fatura que fecha naquele
  mês; do dia do fechamento em diante, na do mês seguinte. O vencimento cai no mesmo mês
  do fechamento quando o dia de vencimento é maior que o de fechamento; senão, no mês
  seguinte. Dia que o mês não tem (31 em fevereiro) vira o último dia do mês. A fatura é
  chamada pelo mês do vencimento ("fatura de dezembro").
- **Parcelas:** "PARCELA 3/10", "PARC 03/10", "3/10" ou "3 DE 10" no fim da descrição.
  As parcelas que faltam são projetadas mês a mês a partir da última que já chegou, com
  o mesmo valor; a que chega de verdade ocupa o lugar da prevista.
"""

import calendar
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.domain.finance.text import normalize

MIN_INSTALLMENTS = 2
MAX_INSTALLMENTS = 48
_INSTALLMENT = re.compile(
    r"^(?P<base>.*?)[\s\-]*(?:PARCELA|PARC\.?)?\s*(?P<k>\d{1,2})\s*(?:/|DE)\s*(?P<n>\d{1,2})$"
)


def clamped(year: int, month: int, day: int) -> date:
    """O dia no mês; se o mês não tem esse dia, o último."""
    return date(year, month, min(day, calendar.monthrange(year, month)[1]))


def add_months(day: date, months: int, keep_day: int | None = None) -> date:
    index = day.year * 12 + day.month - 1 + months
    return clamped(index // 12, index % 12 + 1, keep_day or day.day)


@dataclass(frozen=True, slots=True)
class Invoice:
    closing: date
    due: date

    @property
    def month(self) -> tuple[int, int]:
        """(ano, mês) do vencimento: o nome da fatura."""
        return (self.due.year, self.due.month)


def invoice_of(day: date, *, closing_day: int, due_day: int) -> Invoice:
    closing = clamped(day.year, day.month, closing_day)
    if day >= closing:
        closing = add_months(closing.replace(day=1), 1, closing_day)
    shift = 0 if due_day > closing_day else 1
    due = add_months(closing.replace(day=1), shift, due_day)
    return Invoice(closing, max(due, closing))


def invoice_closing_on(year: int, month: int, *, closing_day: int, due_day: int) -> Invoice:
    """A fatura que vence em (ano, mês)."""
    shift = 0 if due_day > closing_day else 1
    first = add_months(date(year, month, 1), -shift)
    closing = clamped(first.year, first.month, closing_day)
    return Invoice(closing, max(clamped(year, month, due_day), closing))


def parse_installment(description: str) -> tuple[str, int, int] | None:
    """(texto sem a parcela, número, total) ou `None` se não é parcela."""
    match = _INSTALLMENT.match(normalize(description))
    if match is None:
        return None
    number, total = int(match.group("k")), int(match.group("n"))
    base = match.group("base").strip(" -")
    if (
        not base
        or not (1 <= number <= total)
        or not (MIN_INSTALLMENTS <= total <= MAX_INSTALLMENTS)
    ):
        return None
    return base, number, total


@dataclass(frozen=True, slots=True)
class CardEntry:
    posted_on: date
    amount: Decimal  # compra negativa
    text: str


@dataclass(frozen=True, slots=True)
class ProjectedInstallment:
    posted_on: date
    amount: Decimal
    text: str  # descrição sem a parcela
    number: int
    total: int


def project_installments(entries: Iterable[CardEntry]) -> list[ProjectedInstallment]:
    """As parcelas que ainda não chegaram, de cada compra parcelada (mesmo texto, total e
    valor), a partir da última que chegou."""
    seen: dict[tuple[str, int, Decimal], dict[int, date]] = {}
    for item in entries:
        parsed = parse_installment(item.text)
        if parsed is None:
            continue
        base, number, total = parsed
        seen.setdefault((base, total, item.amount), {})[number] = item.posted_on
    projected: list[ProjectedInstallment] = []
    for (base, total, amount), numbers in seen.items():
        last = max(numbers)
        start = numbers[last]
        for number in range(last + 1, total + 1):
            if number in numbers:
                continue
            day = add_months(start, number - last)
            projected.append(ProjectedInstallment(day, amount, base, number, total))
    return sorted(projected, key=lambda p: (p.posted_on, p.text, p.number))
