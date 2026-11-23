"""Mês de referência (`YearMonth`): competência de aportes, proventos e, depois, do IR.

Regra money-and-dates: mês nunca é string solta no domínio. O texto `AAAA-MM` só
existe na borda (API/web).
"""

import calendar
import re
from dataclasses import dataclass
from datetime import date
from typing import Self

from carteira.domain.errors import InvalidTransactionError

# re.ASCII: só 0-9 (dígitos de largura total ou de outras escritas não valem).
_TEXT = re.compile(r"(\d{4})-(\d{2})", re.ASCII)
_MIN_YEAR = 1900
_MAX_YEAR = 9999
_MONTHS = 12


@dataclass(frozen=True, slots=True, order=True)
class YearMonth:
    year: int
    month: int

    def __post_init__(self) -> None:
        if not (_MIN_YEAR <= self.year <= _MAX_YEAR) or not (1 <= self.month <= _MONTHS):
            raise InvalidTransactionError("Mês inválido.")

    @classmethod
    def from_date(cls, day: date) -> Self:
        return cls(day.year, day.month)

    @classmethod
    def parse(cls, text: str) -> Self:
        match = _TEXT.fullmatch(text.strip())
        if match is None:
            raise InvalidTransactionError("Mês inválido (use AAAA-MM).")
        return cls(int(match.group(1)), int(match.group(2)))

    def shift(self, months: int) -> "YearMonth":
        index = self.year * _MONTHS + (self.month - 1) + months
        return YearMonth(index // _MONTHS, index % _MONTHS + 1)

    def next(self) -> "YearMonth":
        return self.shift(1)

    def previous(self) -> "YearMonth":
        return self.shift(-1)

    def first_day(self) -> date:
        return date(self.year, self.month, 1)

    def last_day(self) -> date:
        return date(self.year, self.month, calendar.monthrange(self.year, self.month)[1])

    def __str__(self) -> str:
        return f"{self.year:04d}-{self.month:02d}"


def month_range(start: YearMonth, end: YearMonth) -> list[YearMonth]:
    """Meses de `start` a `end`, inclusive; vazio se `end` vem antes."""
    months: list[YearMonth] = []
    current = start
    while current <= end:
        months.append(current)
        current = current.next()
    return months
