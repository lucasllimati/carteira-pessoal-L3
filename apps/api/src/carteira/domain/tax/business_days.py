"""Dias úteis para o vencimento do DARF ("último dia útil do mês seguinte").

Não é dia útil: sábado, domingo, feriado nacional e os dias sem expediente bancário
em todo o país (segunda e terça de carnaval, Sexta-feira Santa, Corpus Christi e
31/12).
Considerar esses fechamentos deixa o vencimento mostrado igual ou **anterior** ao
real, nunca depois: o app nunca sugere pagar com atraso. Feriado estadual ou
municipal não entra; a tela manda conferir no Sicalc.
"""

from datetime import date, timedelta

from carteira.domain.calendar import YearMonth

_SATURDAY = 5
_EASTER_SHIFTS = (-48, -47, -2, 60)  # carnaval (seg e ter), Sexta-feira Santa, Corpus Christi
# Feriados nacionais fixos: Lei 662/1949 (com a Lei 10.607/2002), Lei 6.802/1980 (12/10)
# e Lei 14.759/2023 (20/11, desde 2024).
_FIXED: tuple[tuple[int, int, int], ...] = (
    (1, 1, 1949),
    (4, 21, 1949),
    (5, 1, 1949),
    (9, 7, 1949),
    (10, 12, 1980),
    (11, 2, 1949),
    (11, 15, 1949),
    (11, 20, 2024),
    (12, 25, 1949),
)


def easter(year: int) -> date:
    """Domingo de Páscoa (algoritmo gregoriano de Meeus/Jones/Butcher)."""
    a = year % 19
    b, c = divmod(year, 100)
    d, e = divmod(b, 4)
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = divmod(c, 4)
    leap = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * leap) // 451
    month, day = divmod(h + leap - 7 * m + 114, 31)
    return date(year, month, day + 1)


def holidays(year: int) -> frozenset[date]:
    fixed = {date(year, month, day) for month, day, since in _FIXED if year >= since}
    fixed.add(date(year, 12, 31))  # sem expediente bancário ao público
    sunday = easter(year)
    return frozenset(fixed | {sunday + timedelta(days=shift) for shift in _EASTER_SHIFTS})


def is_business_day(day: date) -> bool:
    return day.weekday() < _SATURDAY and day not in holidays(day.year)


def last_business_day(month: YearMonth) -> date:
    day = month.last_day()
    while not is_business_day(day):
        day -= timedelta(days=1)
    return day
