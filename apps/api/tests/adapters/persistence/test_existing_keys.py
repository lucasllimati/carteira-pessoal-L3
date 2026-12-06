"""`existing_keys` aceita extratos enormes: as chaves vão em lotes (limite de parâmetros)."""

import pytest
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.repositories import (
    IncomeRepository,
    LedgerRepository,
    UserRepository,
)

pytestmark = pytest.mark.integration

MANY = 70_000  # acima dos 65.535 parâmetros de uma consulta


def test_a_huge_statement_does_not_break_the_duplicate_check(
    session_factory: sessionmaker[Session],
) -> None:
    keys = [f"k{n}" for n in range(MANY)]
    with session_factory.begin() as session:
        row = UserRepository(session).add("chaves@exemplo.com", "hash")
        assert row is not None

        trades = LedgerRepository(session, None).existing_keys(row.id, keys)
        income = IncomeRepository(session, None).existing_keys(row.id, keys)

    assert trades == set()
    assert income == set()
