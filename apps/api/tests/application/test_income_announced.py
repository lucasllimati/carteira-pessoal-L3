"""Anúncios guardados com a data com por vir (`list_announced`), com repositório falso:
estimativa pela quantidade de hoje, sem duplicar o provento e no fuso do app."""

import uuid
from collections.abc import Iterable
from datetime import UTC, date, datetime
from decimal import Decimal
from types import SimpleNamespace
from typing import Any, cast

import pytest

from carteira.api import deps
from carteira.application.income_auto import list_announced
from carteira.domain.income import IncomeKind

ANA = uuid.uuid4()
BIA = uuid.uuid4()


def row(
    ticker: str = "ITSA4",
    rate: str = "0.05",
    com: date = date(2026, 11, 30),
    pay: date = date(2026, 12, 21),
    *,
    kind: IncomeKind = IncomeKind.DIVIDEND,
    key: str | None = None,
) -> SimpleNamespace:
    return SimpleNamespace(
        ticker=ticker,
        kind=kind.value,
        rate=Decimal(rate),
        com_date=com,
        pay_date=pay,
        approved_on=None,
        dedupe_key=key or f"{ticker}|{com}|{pay}|{kind.value}|{rate}",
    )


class FakeIncome:
    """Guarda por pessoa, como o repositório real filtra por `user_id` e carteira."""

    def __init__(self) -> None:
        self.announcements: dict[uuid.UUID, list[SimpleNamespace]] = {}
        self.keys: dict[uuid.UUID, set[str]] = {}
        self.dismissed: dict[uuid.UUID, set[str]] = {}
        self.real: dict[uuid.UUID, dict[tuple[str, IncomeKind, date], list[Decimal]]] = {}

    def list_announcements(self, user_id: uuid.UUID) -> list[SimpleNamespace]:
        return self.announcements.get(user_id, [])

    def existing_keys(self, user_id: uuid.UUID, keys: Iterable[str]) -> set[str]:
        return set(keys) & self.keys.get(user_id, set())

    def dismissed_keys(self, user_id: uuid.UUID) -> set[str]:
        return set(self.dismissed.get(user_id, set()))

    def real_amounts(self, user_id: uuid.UUID) -> dict[tuple[str, IncomeKind, date], list[Decimal]]:
        return self.real.get(user_id, {})


def listed(
    repo: FakeIncome,
    today: date = date(2026, 11, 20),
    user_id: uuid.UUID = ANA,
    quantities: dict[str, Decimal] | None = None,
) -> list[tuple[str, Decimal | None, Decimal | None]]:
    held = {"ITSA4": Decimal(1000)} if quantities is None else quantities
    found = list_announced(cast(Any, repo), user_id, held, today=today)
    return [(item.announcement.ticker, item.quantity, item.amount) for item in found]


def test_before_the_record_date_the_estimate_uses_todays_quantity() -> None:
    repo = FakeIncome()
    repo.announcements[ANA] = [row()]

    found = list_announced(cast(Any, repo), ANA, {"ITSA4": Decimal(1000)}, today=date(2026, 11, 20))

    assert [(f.quantity, f.amount) for f in found] == [(Decimal(1000), Decimal("50.00"))]
    [item] = found
    assert item.event is not None
    assert (item.event.ex_date, item.event.pay_date) == (date(2026, 11, 30), date(2026, 12, 21))


def test_reading_twice_gives_the_same_answer() -> None:
    repo = FakeIncome()
    repo.announcements[ANA] = [row(), row("HGLG11", "1.10", kind=IncomeKind.FII_INCOME)]
    quantities = {"ITSA4": Decimal(1000), "HGLG11": Decimal(30)}

    assert listed(repo, quantities=quantities) == listed(repo, quantities=quantities)
    assert len(listed(repo, quantities=quantities)) == 2


def test_after_the_record_date_it_waits_without_a_value() -> None:
    repo = FakeIncome()
    repo.announcements[ANA] = [row()]

    assert listed(repo, today=date(2026, 12, 1)) == [("ITSA4", None, None)]


def test_once_paid_it_leaves_the_agenda() -> None:
    repo = FakeIncome()
    repo.announcements[ANA] = [row()]

    assert listed(repo, today=date(2026, 12, 22)) == []


def test_an_announcement_that_became_income_is_not_shown_twice() -> None:
    repo = FakeIncome()
    stored = row()
    repo.announcements[ANA] = [stored]
    repo.keys[ANA] = {stored.dedupe_key}  # a busca depois da data com criou o estimado

    assert listed(repo, today=date(2026, 12, 1)) == []


def test_a_dismissed_estimate_does_not_come_back_as_announced() -> None:
    repo = FakeIncome()
    stored = row()
    repo.announcements[ANA] = [stored]
    repo.dismissed[ANA] = {stored.dedupe_key}

    assert listed(repo) == []


def test_income_entered_by_hand_covers_the_announcement() -> None:
    repo = FakeIncome()
    repo.announcements[ANA] = [
        row(),
        row(rate="0.02", kind=IncomeKind.DIVIDEND, key="segundo"),
    ]
    repo.real[ANA] = {("ITSA4", IncomeKind.DIVIDEND, date(2026, 12, 21)): [Decimal("49.90")]}

    assert listed(repo) == [("ITSA4", Decimal(1000), Decimal("20.00"))]


def test_a_changed_announcement_shows_only_the_new_value() -> None:
    repo = FakeIncome()
    repo.announcements[ANA] = [row()]
    first = listed(repo)
    repo.announcements[ANA] = [row(rate="0.07")]  # a busca trocou o anúncio corrigido

    assert first == [("ITSA4", Decimal(1000), Decimal("50.00"))]
    assert listed(repo) == [("ITSA4", Decimal(1000), Decimal("70.00"))]


def test_a_cancelled_announcement_leaves() -> None:
    repo = FakeIncome()
    repo.announcements[ANA] = [row()]
    repo.announcements[ANA] = []  # a busca não o encontrou mais na B3

    assert listed(repo) == []


def test_without_a_position_today_there_is_nothing_to_estimate() -> None:
    repo = FakeIncome()
    repo.announcements[ANA] = [row()]

    assert listed(repo, quantities={}) == []


def test_each_person_sees_only_their_announcements() -> None:
    repo = FakeIncome()
    repo.announcements[ANA] = [row()]
    repo.keys[BIA] = {row().dedupe_key}

    assert listed(repo, user_id=BIA) == []
    assert len(listed(repo)) == 1  # a chave da Bia não apaga o anúncio da Ana


@pytest.mark.parametrize(
    ("utc", "expected"),
    [
        # 30/11 às 22h30 em São Paulo: ainda é a data com, estima pela quantidade de hoje.
        (datetime(2026, 12, 1, 1, 30, tzinfo=UTC), ("ITSA4", Decimal(1000), Decimal("50.00"))),
        # 1º/12 às 0h30 em São Paulo: a data com passou, espera a próxima busca.
        (datetime(2026, 12, 1, 3, 30, tzinfo=UTC), ("ITSA4", None, None)),
    ],
)
def test_the_record_date_turns_at_midnight_in_sao_paulo(
    monkeypatch: pytest.MonkeyPatch, utc: datetime, expected: tuple[object, ...]
) -> None:
    class Clock(datetime):
        @classmethod
        def now(cls, tz: Any = None) -> "Clock":
            return cast(Clock, utc.astimezone(tz))

    monkeypatch.setattr(deps, "datetime", Clock)
    settings = SimpleNamespace(app_timezone="America/Sao_Paulo")
    request = SimpleNamespace(app=SimpleNamespace(state=SimpleNamespace(settings=settings)))
    repo = FakeIncome()
    repo.announcements[ANA] = [row()]

    assert listed(repo, today=deps.today(cast(Any, request))) == [expected]
