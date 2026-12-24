"""Histórico público do ativo: ordem, total do ano em ações de hoje e falha do provedor."""

from collections.abc import Mapping
from datetime import date
from decimal import Decimal
from fractions import Fraction

from carteira.application.public_history import SINCE, PublicHistory, YearTotal, load_history
from carteira.domain.money import Currency

TODAY = date(2026, 12, 24)
type Dividends = list[tuple[date, Decimal]] | None
type Splits = list[tuple[date, Fraction]] | None


class Fake:
    def __init__(self, dividends: Dividends, splits: Splits) -> None:
        self._dividends, self._splits = dividends, splits
        self.asked: list[Mapping[str, tuple[Currency, date, date]]] = []

    def dividends(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, Dividends]:
        self.asked.append(requests)
        return dict.fromkeys(requests, self._dividends)

    def splits(self, assets: Mapping[str, Currency]) -> dict[str, Splits]:
        return dict.fromkeys(assets, self._splits)


def load(dividends: Dividends, splits: Splits) -> PublicHistory | None:
    return load_history(Fake(dividends, splits), "ZZZZ", Currency.USD, today=TODAY)


def test_years_are_compared_in_todays_shares_and_the_list_keeps_the_original_value() -> None:
    found = load(
        [
            (date(2019, 5, 10), Decimal("4.00")),
            (date(2020, 8, 31), Decimal("0.90")),  # já no dia do desdobramento: valor novo
            (date(2020, 11, 6), Decimal("0.80")),
        ],
        [(date(2020, 8, 31), Fraction(4))],
    )
    assert found is not None
    assert found.years == [
        YearTotal(2020, Decimal("1.700000"), 2),
        YearTotal(2019, Decimal("1.000000"), 1),
    ]
    assert found.last_12_months == 0  # nada nos últimos 12 meses
    assert found.dividends[-1] == (date(2019, 5, 10), Decimal("4.00"))
    assert found.dividends[0][0] == date(2020, 11, 6)


def test_never_paid_is_an_answer_but_half_an_answer_is_a_failure() -> None:
    empty = load([], [(date(2022, 8, 25), Fraction(3))])
    assert empty is not None
    assert (empty.dividends, empty.years, len(empty.splits)) == ([], [], 1)
    assert load(None, []) is None
    assert load([], None) is None


def test_the_same_period_is_asked_for_everyone() -> None:
    fake = Fake([], [])
    load_history(fake, "ZZZZ", Currency.USD, today=TODAY)
    assert fake.asked == [{"ZZZZ": (Currency.USD, SINCE, TODAY)}]


def test_last_twelve_months_in_todays_shares_leave_out_the_older_and_the_future() -> None:
    found = load(
        [
            (date(2025, 12, 24), Decimal("9.00")),  # faz um ano hoje: fora
            (date(2025, 12, 25), Decimal("2.00")),  # antes do desdobramento: vale metade
            (date(2026, 12, 24), Decimal("0.50")),
            (date(2026, 12, 28), Decimal("7.00")),  # ainda por vir
        ],
        [(date(2026, 6, 1), Fraction(2))],
    )
    assert found is not None
    assert found.last_12_months == Decimal("1.50")
