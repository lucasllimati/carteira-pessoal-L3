"""Evolução da carteira no tempo, derivada do ledger salvo."""

import uuid
from datetime import date

from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.domain.calendar import YearMonth
from carteira.domain.portfolio.history import MonthlyFlow, monthly_history


def load_history(repo: LedgerRepository, user_id: uuid.UUID, today: date) -> list[MonthlyFlow]:
    """Aportes e valor aplicado mês a mês, do primeiro lançamento até o mês de `today`."""
    return monthly_history(repo.list_trades(user_id), until=YearMonth.from_date(today))
