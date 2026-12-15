"""Conferência do histórico só dos ativos tocados.

Os ativos não interferem entre si no ledger: reler e refazer a carteira inteira a cada
escrita custava mais a cada negociação nova. Estas funções leem só o ledger dos ativos
citados (já com o código de hoje, por apelido), numa leitura só (duas consultas) e na
mesma ordem do ledger inteiro, e refazem tudo num único `build_portfolio`: o erro é o
mesmo que a leitura do ledger inteiro daria, porque os outros ativos já fechavam (toda
escrita passa por aqui). Erro de domínio sobe e desfaz a transação.
"""

import uuid
from collections.abc import Iterable

from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.application.income_per_share import rescale_income
from carteira.domain.ledger import LedgerEntry
from carteira.domain.portfolio.position import build_portfolio
from carteira.domain.ticker_alias import resolve


def ledger_of_tickers(
    repo: LedgerRepository, user_id: uuid.UUID, codes: Iterable[str]
) -> list[LedgerEntry]:
    """O ledger dos ativos citados (códigos antigos viram o de hoje), sem repetir."""
    wanted = set(codes)
    if not wanted:
        return []
    aliases = repo.ticker_aliases(user_id)
    return repo.list_ledger_of_tickers(user_id, {resolve(aliases, code) for code in wanted})


def revalidate(repo: LedgerRepository, user_id: uuid.UUID, codes: Iterable[str]) -> None:
    """Refaz só os ativos citados; `DomainError` se o histórico deles deixou de fechar.

    Também refaz os proventos por cota desses ativos (ADR 0023): corrigir o passado
    corrige o provento dali para frente, na mesma transação.
    """
    touched = set(codes)
    if not touched:
        return
    aliases = repo.ticker_aliases(user_id)
    current = {resolve(aliases, code) for code in touched}
    entries = repo.list_ledger_of_tickers(user_id, current)
    build_portfolio(entries)
    rescale_income(repo, user_id, current, entries)
