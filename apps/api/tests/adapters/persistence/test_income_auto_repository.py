"""Proventos automáticos no banco: origem, bruto, chaves naturais e substituição pelo
arquivo da B3."""

import uuid
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.repositories import IncomeRepository, UserRepository
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import Currency, Money

pytestmark = pytest.mark.integration


def event(ticker: str, kind: IncomeKind, amount: str, pay: date) -> IncomeEvent:
    return IncomeEvent(pay, ticker, kind, Money(Decimal(amount), Currency.BRL))


def person(session: Session) -> tuple[uuid.UUID, uuid.UUID]:
    user = UserRepository(session).add("ana@example.com", "hash-qualquer")
    assert user is not None
    return user.id, PortfolioRepository(session).main(user.id).id


def test_origin_and_gross_are_kept(session_factory: sessionmaker[Session]) -> None:
    with session_factory.begin() as session:
        user_id, portfolio = person(session)
        repo = IncomeRepository(session, portfolio)
        repo.add_events(
            user_id, None, [(event("ITSA4", IncomeKind.DIVIDEND, "10", date(2026, 3, 2)), "m1")]
        )
        repo.add_auto(
            user_id,
            [(event("ITSA4", IncomeKind.JCP, "20.00", date(2026, 3, 2)), Decimal("24.24"), "a1")],
        )

        rows = {row.dedupe_key: (row.origin, row.gross_amount) for row in repo.list_rows(user_id)}

    assert rows == {"m1": ("manual", None), "a1": ("auto", Decimal("24.24"))}


def test_natural_keys_ignore_the_automatic_ones(session_factory: sessionmaker[Session]) -> None:
    with session_factory.begin() as session:
        user_id, portfolio = person(session)
        repo = IncomeRepository(session, portfolio)
        repo.add_events(
            user_id, None, [(event("ITSA4", IncomeKind.DIVIDEND, "10", date(2026, 3, 2)), "m1")]
        )
        repo.add_auto(
            user_id,
            [(event("ITSA4", IncomeKind.JCP, "20.00", date(2026, 3, 2)), Decimal("24.24"), "a1")],
        )

        keys = repo.natural_keys(user_id)

    assert keys == {("ITSA4", IncomeKind.DIVIDEND, date(2026, 3, 2))}


def test_the_file_replaces_the_automatic_ones(session_factory: sessionmaker[Session]) -> None:
    with session_factory.begin() as session:
        user_id, portfolio = person(session)
        repo = IncomeRepository(session, portfolio)
        repo.add_auto(
            user_id,
            [
                (event("ITSA4", IncomeKind.JCP, "20.00", date(2026, 3, 2)), Decimal("24.24"), "a1"),
                (
                    event("HGLG11", IncomeKind.FII_INCOME, "35.10", date(2026, 11, 16)),
                    Decimal("35.10"),
                    "a2",
                ),
            ],
        )

        removed = repo.remove_auto(user_id, [("ITSA4", IncomeKind.JCP, date(2026, 3, 2))])

        left = [row.dedupe_key for row in repo.list_rows(user_id)]

    assert removed == 1
    assert left == ["a2"]
