"""Conferência do histórico só dos ativos tocados.

Os ativos não interferem entre si no ledger: reler e refazer a carteira inteira a cada
escrita custava mais a cada negociação nova. Estas funções leem só o ledger de cada ativo
(já com o código de hoje, por apelido). Erro de domínio sobe e desfaz a transação.
"""

import uuid
from collections.abc import Iterable

from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.domain.ledger import LedgerEntry
from carteira.domain.portfolio.position import build_portfolio
from carteira.domain.ticker_alias import resolve


def ledger_of_tickers(
    repo: LedgerRepository, user_id: uuid.UUID, codes: Iterable[str]
) -> list[LedgerEntry]:
    """O ledger dos ativos citados (códigos antigos viram o de hoje), sem repetir."""
    aliases = repo.ticker_aliases(user_id)
    entries: list[LedgerEntry] = []
    for code in sorted({resolve(aliases, code) for code in codes}):
        entries += repo.list_ledger_of(user_id, code)
    return entries


def revalidate(repo: LedgerRepository, user_id: uuid.UUID, codes: Iterable[str]) -> None:
    """Refaz só os ativos citados; `DomainError` se o histórico deles deixou de fechar."""
    aliases = repo.ticker_aliases(user_id)
    for code in sorted({resolve(aliases, code) for code in codes}):
        build_portfolio(repo.list_ledger_of(user_id, code))
