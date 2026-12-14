"""Proventos automáticos no banco: origem, bruto, chaves naturais e substituição pelo
arquivo da B3."""

import uuid
from datetime import date, timedelta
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


def test_real_amounts_ignore_the_automatic_ones(session_factory: sessionmaker[Session]) -> None:
    with session_factory.begin() as session:
        user_id, portfolio = person(session)
        repo = IncomeRepository(session, portfolio)
        repo.add_events(
            user_id,
            None,
            [
                (event("ITSA4", IncomeKind.DIVIDEND, "10", date(2026, 3, 2)), "m1"),
                (event("ITSA4", IncomeKind.DIVIDEND, "12", date(2026, 3, 2)), "m2"),
            ],
        )
        repo.add_auto(
            user_id,
            [(event("ITSA4", IncomeKind.JCP, "20.00", date(2026, 3, 2)), Decimal("24.24"), "a1")],
        )

        real = repo.real_amounts(user_id)

    assert {k: sorted(v) for k, v in real.items()} == {
        ("ITSA4", IncomeKind.DIVIDEND, date(2026, 3, 2)): [Decimal("10.00"), Decimal("12.00")]
    }


def test_many_estimates_are_written_in_batches(session_factory: sessionmaker[Session]) -> None:
    """Histórico longo: mais linhas do que cabem num INSERT só (65.535 parâmetros)."""
    items = [
        (event("HGLG11", IncomeKind.FII_INCOME, "1.00", date(2026, 3, 2)), Decimal("1.00"), f"k{i}")
        for i in range(5001)
    ]
    with session_factory.begin() as session:
        user_id, portfolio = person(session)
        repo = IncomeRepository(session, portfolio)

        created = repo.add_auto(user_id, items)

        assert created == 5001
        assert repo.count(user_id) == 5001


def test_many_replaced_keys_are_removed_in_batches(
    session_factory: sessionmaker[Session],
) -> None:
    """Arquivo com mais trios (ativo, tipo, pagamento) do que cabem num DELETE só."""
    keys = [
        ("HGLG11", IncomeKind.FII_INCOME, date(2000, 1, 1) + timedelta(days=i))
        for i in range(22_000)
    ]
    with session_factory.begin() as session:
        user_id, portfolio = person(session)
        repo = IncomeRepository(session, portfolio)
        repo.add_auto(
            user_id,
            [(event("HGLG11", IncomeKind.FII_INCOME, "1.00", keys[-1][2]), Decimal(1), "a1")],
        )

        removed = repo.remove_auto(user_id, keys)

    assert removed == 1


def test_estimates_are_updated_and_removed_by_id(session_factory: sessionmaker[Session]) -> None:
    with session_factory.begin() as session:
        user_id, portfolio = person(session)
        repo = IncomeRepository(session, portfolio)
        repo.add_auto(
            user_id,
            [
                (event("ITSA4", IncomeKind.JCP, "20.00", date(2026, 3, 2)), Decimal("24.24"), "a1"),
                (event("ITSA3", IncomeKind.DIVIDEND, "5.00", date(2026, 3, 2)), Decimal("5"), "a2"),
            ],
        )
        rows = {row.dedupe_key: row for row in repo.list_auto(user_id)}
        changed = event("ITSA4", IncomeKind.JCP, "10.00", date(2026, 3, 2))

        repo.update_auto(user_id, [(rows["a1"].id, changed, Decimal("12.12"))])
        removed = repo.delete_ids(user_id, [rows["a2"].id])

        left = [(r.dedupe_key, r.amount, r.gross_amount) for r in repo.list_auto(user_id)]

    assert removed == 1
    assert left == [("a1", Decimal("10.00"), Decimal("12.12"))]


def test_dismissed_estimates_are_remembered_per_portfolio(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory.begin() as session:
        user_id, main = person(session)
        other = PortfolioRepository(session).add(user_id, "Acompanhamento").id
        IncomeRepository(session, main).dismiss(user_id, "a1")
        IncomeRepository(session, main).dismiss(user_id, "a1")  # de novo: sem erro

        assert IncomeRepository(session, main).dismissed_keys(user_id) == {"a1"}
        assert IncomeRepository(session, other).dismissed_keys(user_id) == set()


def test_estimates_stay_in_their_portfolio_and_person(
    session_factory: sessionmaker[Session],
) -> None:
    """Isolamento: outra carteira da mesma pessoa e outra pessoa não leem, não apagam e
    não substituem os estimados."""
    jcp = event("ITSA4", IncomeKind.JCP, "20.00", date(2026, 3, 2))
    with session_factory.begin() as session:
        user_id, main = person(session)
        other = PortfolioRepository(session).add(user_id, "Acompanhamento").id
        stranger = UserRepository(session).add("bia@example.com", "hash-qualquer")
        assert stranger is not None
        stranger_main = PortfolioRepository(session).main(stranger.id).id
        IncomeRepository(session, main).add_auto(user_id, [(jcp, Decimal("24.24"), "a1")])
        IncomeRepository(session, main).add_events(user_id, None, [(jcp, "m1")])
        [auto] = IncomeRepository(session, main).list_auto(user_id)

        for repo, owner in (
            (IncomeRepository(session, other), user_id),
            (IncomeRepository(session, stranger_main), stranger.id),
            (IncomeRepository(session, main), stranger.id),
        ):
            assert repo.list_auto(owner) == []
            assert repo.real_amounts(owner) == {}
            assert repo.remove_auto(owner, [("ITSA4", IncomeKind.JCP, date(2026, 3, 2))]) == 0
            assert repo.delete_ids(owner, [auto.id]) == 0
            repo.update_auto(
                owner,
                [(auto.id, event("ITSA4", IncomeKind.JCP, "1", date(2026, 3, 2)), Decimal(1))],
            )

        assert [r.amount for r in IncomeRepository(session, main).list_auto(user_id)] == [
            Decimal("20.00")
        ]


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


def test_many_estimates_are_updated_at_once_and_a_manual_row_never(
    session_factory: sessionmaker[Session],
) -> None:
    """DE-12: um UPDATE em lote; a linha manual com o mesmo id pedido fica como está."""
    with session_factory.begin() as session:
        user_id, portfolio = person(session)
        repo = IncomeRepository(session, portfolio)
        jcp = event("ITSA4", IncomeKind.JCP, "20.00", date(2026, 3, 2))
        repo.add_auto(
            user_id,
            [
                (jcp, Decimal("24.24"), "a1"),
                (event("ITSA3", IncomeKind.JCP, "8.00", date(2026, 3, 2)), Decimal("9"), "a2"),
            ],
        )
        repo.add_events(user_id, None, [(jcp, "m1")])
        autos = {row.dedupe_key: row.id for row in repo.list_auto(user_id)}
        manual = next(r for r in repo.list_rows(user_id) if r.dedupe_key == "m1")
        changed = event("ITSA4", IncomeKind.JCP, "1.00", date(2026, 3, 2))

        repo.update_auto(
            user_id,
            [
                (autos["a1"], changed, Decimal(1)),
                (autos["a2"], event("ITSA3", IncomeKind.JCP, "2.00", date(2026, 3, 2)), Decimal(2)),
                (manual.id, changed, Decimal(1)),
            ],
        )
        session.expire_all()

        left = sorted((r.dedupe_key, r.amount) for r in repo.list_rows(user_id))

    assert left == [("a1", Decimal("1.00")), ("a2", Decimal("2.00")), ("m1", Decimal("20.00"))]
