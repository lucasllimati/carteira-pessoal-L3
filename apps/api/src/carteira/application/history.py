"""Evolução da carteira no tempo, derivada do ledger salvo."""

import uuid
from datetime import date

from carteira.adapters.persistence.repositories import AssetRepository, LedgerRepository
from carteira.application.allocation import load_classes, resolve_keys
from carteira.domain.calendar import YearMonth
from carteira.domain.money import Currency
from carteira.domain.portfolio.custom_classes import ClassKey
from carteira.domain.portfolio.history import MonthlyFlow, monthly_history


def load_history(
    repo: LedgerRepository,
    user_id: uuid.UUID,
    today: date,
    *,
    of: tuple[AssetRepository, ClassKey] | None = None,
) -> list[MonthlyFlow]:
    """Aportes e valor aplicado mês a mês, do primeiro lançamento até o mês de `today`; com
    `of`, só dos ativos daquela classe (a de hoje de cada um)."""
    entries = repo.list_ledger(user_id)
    if of is not None:
        assets, asset_class = of
        known = load_classes(assets, user_id)
        tickers = {entry.ticker for entry in entries}
        mine: set[str] = set()
        for currency in Currency:
            found = resolve_keys(((ticker, currency) for ticker in tickers), known)
            mine |= {ticker for ticker in tickers if found[ticker] == asset_class}
        entries = [entry for entry in entries if entry.ticker in mine]
    return monthly_history(entries, until=YearMonth.from_date(today))
