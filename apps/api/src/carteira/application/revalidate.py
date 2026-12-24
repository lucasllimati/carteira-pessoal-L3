"""Conferência do histórico só dos ativos tocados.

Os ativos não interferem entre si no ledger: reler e refazer a carteira inteira a cada
escrita custava mais a cada negociação nova. Estas funções leem só o ledger dos ativos
citados (já com o código de hoje, por apelido), numa leitura só (duas consultas) e na
mesma ordem do ledger inteiro, e refazem tudo num único `build_portfolio`: o erro é o
mesmo que a leitura do ledger inteiro daria, porque os outros ativos já fechavam (toda
escrita passa por aqui). Erro de domínio sobe e desfaz a transação.

A exceção é a venda maior que a posição que a pessoa escolheu lançar assim mesmo
(`accept_shortfall`): ela fica marcada (`Trade.accepts_shortfall`), o ledger fecha com o que
havia e a central de inconsistências avisa até a compra que falta entrar.
"""

import uuid
from collections.abc import Collection, Iterable, Sequence
from dataclasses import replace

from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.application.income_per_share import rescale_income
from carteira.domain.errors import InsufficientPositionError
from carteira.domain.ledger import LedgerEntry, Trade, TradeSide
from carteira.domain.portfolio.position import build_portfolio, replay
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


def revalidate(
    repo: LedgerRepository,
    user_id: uuid.UUID,
    codes: Iterable[str],
    *,
    accept_shortfall: bool = False,
) -> None:
    """Refaz só os ativos citados; `DomainError` se o histórico deles deixou de fechar.

    `accept_shortfall`: a pessoa pediu para gravar mesmo com uma venda maior que a posição;
    as que passam ficam marcadas. Também refaz os proventos por cota desses ativos (ADR
    0023): corrigir o passado corrige o provento dali para frente, na mesma transação.
    """
    touched = set(codes)
    if not touched:
        return
    aliases = repo.ticker_aliases(user_id)
    current = {resolve(aliases, code) for code in touched}
    entries = repo.list_ledger_of_tickers(user_id, current)
    try:
        build_portfolio(entries)
    except InsufficientPositionError:
        if not accept_shortfall:
            raise
        repo.accept_shortfall(user_id, _larger_sales(repo, user_id, current, entries))
        entries = repo.list_ledger_of_tickers(user_id, current)
        build_portfolio(entries)
    rescale_income(repo, user_id, current, entries)


def _larger_sales(
    repo: LedgerRepository,
    user_id: uuid.UUID,
    tickers: Collection[str],
    entries: Sequence[LedgerEntry],
) -> set[uuid.UUID]:
    """As vendas que passam do que havia em carteira, na ordem do ledger."""
    ids: dict[int, uuid.UUID] = {}
    tolerant: list[LedgerEntry] = []
    for ticker in sorted(tickers):
        for trade_id, trade, _ in repo.list_trades_with_source(user_id, ticker=ticker):
            entry = replace(trade, accepts_shortfall=trade.side is TradeSide.SELL)
            ids[id(entry)] = trade_id
            tolerant.append(entry)
    tolerant += [entry for entry in entries if not isinstance(entry, Trade)]
    return {
        ids[id(step.entry)]
        for step in replay(tolerant)
        if any(sale.shortfall > 0 for sale in step.sales)
    }
