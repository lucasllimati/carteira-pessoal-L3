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
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import Decimal, localcontext

from carteira.domain.finance.budget import BudgetStatus, status_of
from carteira.domain.finance.text import normalize
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT

MIN_INSTALLMENTS = 2
MAX_INSTALLMENTS = 48
# Só o fim da descrição é olhado (sem `.*?` no começo: linear no tamanho do texto).
_TAIL = 24
_INSTALLMENT = re.compile(
    r"(?P<word>PARCELA|PARC\.?)?\s*(?P<k>\d{1,2})\s*(?P<sep>/|DE)\s*(?P<n>\d{1,2})$"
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


def billed_on(day: date, chosen: date | None, *, closing_day: int, due_day: int) -> date:
    """O dia que decide a fatura. É o da compra, menos quando a pessoa disse que ela caiu na
    fatura vizinha (`chosen`, o mês do vencimento): perto do fechamento, vale o dia em que a
    loja mandou a cobrança. Aí é o primeiro dia da fatura seguinte ou o último da anterior.
    Longe disso (a data da compra mudou depois), a escolha não vale mais."""
    if chosen is None:
        return day
    own = invoice_of(day, closing_day=closing_day, due_day=due_day)
    year, month = own.month
    gap = (chosen.year - year) * 12 + chosen.month - month
    if gap == 1:
        return own.closing
    if gap == -1:
        return add_months(own.closing.replace(day=1), -1, closing_day) - timedelta(days=1)
    return day


def invoice_closing_on(year: int, month: int, *, closing_day: int, due_day: int) -> Invoice:
    """A fatura que vence em (ano, mês)."""
    shift = 0 if due_day > closing_day else 1
    first = add_months(date(year, month, 1), -shift)
    closing = clamped(first.year, first.month, closing_day)
    return Invoice(closing, max(clamped(year, month, due_day), closing))


@dataclass(frozen=True, slots=True)
class Installment:
    base: str  # descrição sem a parcela
    number: int
    total: int
    explicit: bool  # "PARCELA"/"PARC"/"DE": não é uma data como "05/11"


def read_installment(description: str) -> Installment | None:
    text = normalize(description)
    head = max(0, len(text) - _TAIL)
    match = _INSTALLMENT.search(text, head)
    if match is None:
        return None
    number, total = int(match.group("k")), int(match.group("n"))
    base = text[: match.start()].strip(" -")
    if (
        not base
        or not (1 <= number <= total)
        or not (MIN_INSTALLMENTS <= total <= MAX_INSTALLMENTS)
    ):
        return None
    explicit = match.group("word") is not None or match.group("sep") == "DE"
    return Installment(base, number, total, explicit)


def parse_installment(description: str) -> tuple[str, int, int] | None:
    """(texto sem a parcela, número, total) ou `None` se não é parcela."""
    found = read_installment(description)
    return (found.base, found.number, found.total) if found else None


@dataclass(frozen=True, slots=True)
class CardEntry:
    posted_on: date
    amount: Decimal  # compra negativa
    text: str
    category_id: uuid.UUID | None = None


@dataclass(frozen=True, slots=True)
class ProjectedInstallment:
    posted_on: date
    amount: Decimal
    text: str  # descrição sem a parcela
    number: int
    total: int
    category_id: uuid.UUID | None = None  # a da parcela mais recente que chegou


@dataclass(slots=True)
class _Purchase:
    explicit: bool
    numbers: dict[int, tuple[date, Decimal]]
    categories: dict[int, uuid.UUID | None]


def _purchases(entries: Iterable[CardEntry]) -> dict[tuple[str, int], _Purchase]:
    """Compras parceladas por (texto, total). Estornos (valor positivo) ficam de fora."""
    found: dict[tuple[str, int], _Purchase] = {}
    for item in entries:
        if item.amount >= 0:
            continue
        parsed = read_installment(item.text)
        if parsed is None:
            continue
        group = found.setdefault(
            (parsed.base, parsed.total), _Purchase(explicit=False, numbers={}, categories={})
        )
        group.explicit = group.explicit or parsed.explicit
        group.numbers[parsed.number] = (item.posted_on, item.amount)
        group.categories[parsed.number] = item.category_id
    return found


def project_installments(
    entries: Iterable[CardEntry], start: date | None = None, end: date | None = None
) -> list[ProjectedInstallment]:
    """As parcelas que ainda não chegaram de cada compra parcelada (mesmo texto e total),
    mês a mês a partir da última que chegou e com o valor dela (a 1ª pode ter outros
    centavos). Sem a palavra parcela ("05/11" pode ser uma data), só com duas parcelas
    da compra. Com `start`/`end`, só as que caem em [start, end): no máximo duas contas por
    compra, sem gerar todas as futuras."""
    projected: list[ProjectedInstallment] = []
    for (base, total), group in _purchases(entries).items():
        if not group.explicit and len(group.numbers) < MIN_INSTALLMENTS:
            continue
        last = max(group.numbers)
        anchor, amount = group.numbers[last]
        if start is None or end is None:
            offsets = range(1, total - last + 1)
        else:
            gap = (end.year - anchor.year) * 12 + end.month - anchor.month
            offsets = range(max(1, gap - 2), min(total - last, gap + 1) + 1)
        for offset in offsets:
            number = last + offset
            day = add_months(anchor, offset)
            if number in group.numbers:
                continue
            if start is not None and end is not None and not (start <= day < end):
                continue
            projected.append(
                ProjectedInstallment(day, amount, base, number, total, group.categories[last])
            )
    return sorted(projected, key=lambda p: (p.posted_on, p.text, p.number))


@dataclass(frozen=True, slots=True)
class LimitUsage:
    limit: Decimal
    used: Decimal  # dívida de hoje (sem crédito) + parcelas que ainda vêm
    available: Decimal  # negativo: passou do limite
    pct_used: Decimal  # uma casa
    status: BudgetStatus


def limit_usage(limit: Decimal, *, debt: Decimal, upcoming: Decimal) -> LimitUsage:
    """Quanto do limite está comprometido: o que se deve hoje (um crédito no cartão não
    libera além do limite) mais as parcelas futuras, que o banco já reserva. A situação
    segue a do orçamento: aviso a partir de 80%, passou acima de 100%."""
    used = max(debt, Decimal(0)) + upcoming
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        pct = (used / limit * 100).quantize(Decimal("0.1")) if limit > 0 else Decimal(0)
    return LimitUsage(limit, used, limit - used, pct, status_of(used, limit))
