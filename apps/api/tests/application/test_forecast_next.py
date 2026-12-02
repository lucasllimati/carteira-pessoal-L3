"""Próximo mês de uma previsão (Finanças F3b): sem montar décadas de ocorrências."""

import uuid
from datetime import date
from decimal import Decimal

from carteira.application.finance.forecasts import ForecastView, next_occurrence
from carteira.domain.calendar import YearMonth

TODAY = date(2026, 12, 2)


def view(start: YearMonth, every: int | None, end: YearMonth | None = None) -> ForecastView:
    return ForecastView(uuid.uuid4(), "Previsão", uuid.uuid4(), Decimal(1), start, every, end)


def test_the_next_month_follows_the_interval_from_the_anchor() -> None:
    assert next_occurrence(view(YearMonth(2020, 1), 12), TODAY) == YearMonth(2027, 1)
    assert next_occurrence(view(YearMonth(2026, 11), 2), TODAY) == YearMonth(2027, 1)
    assert next_occurrence(view(YearMonth(2026, 12), 1), TODAY) == YearMonth(2026, 12)


def test_a_once_far_ahead_is_still_found() -> None:
    assert next_occurrence(view(YearMonth(2090, 5), None), TODAY) == YearMonth(2090, 5)


def test_what_already_ended_has_no_next_month() -> None:
    assert next_occurrence(view(YearMonth(2026, 1), 1, YearMonth(2026, 11)), TODAY) is None
    assert next_occurrence(view(YearMonth(2026, 3), None), TODAY) is None
