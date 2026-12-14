"""`warm-prices`: aquece o cache público de cotações só com os códigos digitados (DE-4)."""

from collections.abc import Mapping
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.repositories import PriceHistoryRepository
from carteira.admin import main, warm_prices
from carteira.application.price_history import HISTORY_START
from carteira.domain.errors import DomainError
from carteira.domain.money import Currency

pytestmark = pytest.mark.integration

TODAY = date(2026, 12, 14)


class FakeProvider:
    def __init__(self, answers: Mapping[str, dict[date, Decimal] | None]) -> None:
        self.answers = answers
        self.asked: list[dict[str, tuple[Currency, date, date]]] = []

    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        self.asked.append(dict(requests))
        return {ticker: self.answers.get(ticker) for ticker in requests}


def test_the_whole_history_is_fetched_once_and_reported(
    session_factory: sessionmaker[Session],
) -> None:
    provider = FakeProvider(
        {"ITSA4": {date(2001, 2, 1): Decimal(3), date(2026, 12, 10): Decimal(11)}, "XXXX3": {}}
    )

    report = warm_prices(session_factory, provider, [" itsa4", "XXXX3"], Currency.BRL, TODAY)

    assert provider.asked == [
        {
            "ITSA4": (Currency.BRL, HISTORY_START, date(2026, 12, 13)),
            "XXXX3": (Currency.BRL, HISTORY_START, date(2026, 12, 13)),
        }
    ]
    assert "ITSA4: 2 fechamentos até 10/12/2026" in report
    assert "XXXX3: sem fechamentos (confira o código)" in report
    with session_factory() as session:
        covered = PriceHistoryRepository(session).coverages([("ITSA4", Currency.BRL)])
    assert covered == {("ITSA4", Currency.BRL): (HISTORY_START, date(2026, 12, 11))}

    warm_prices(session_factory, provider, ["ITSA4"], Currency.BRL, TODAY)
    assert len(provider.asked) == 2
    assert provider.asked[1] == {"ITSA4": (Currency.BRL, date(2026, 12, 12), date(2026, 12, 13))}


def test_a_failed_request_is_reported_and_not_marked(
    session_factory: sessionmaker[Session],
) -> None:
    report = warm_prices(
        session_factory, FakeProvider({"ITSA4": None}), ["ITSA4"], Currency.BRL, TODAY
    )

    assert "ITSA4: sem fechamentos (confira o código)" in report
    with session_factory() as session:
        assert PriceHistoryRepository(session).coverages([("ITSA4", Currency.BRL)]) == {}


def test_an_invalid_code_is_refused_before_any_request(
    session_factory: sessionmaker[Session],
) -> None:
    provider = FakeProvider({})

    with pytest.raises(DomainError):
        warm_prices(session_factory, provider, ["ITSA4", "../x y"], Currency.BRL, TODAY)

    assert provider.asked == []


def test_the_command_needs_at_least_one_code() -> None:
    with pytest.raises(SystemExit):
        main(["warm-prices"])
