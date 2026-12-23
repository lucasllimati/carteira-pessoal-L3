"""Faixa de preço (30, 60, 90 e 120 dias) dos ativos da carteira e da lista de acompanhamento.

Lê os fechamentos diários do cache global (`price_history`, ADR 0006) e calcula média, mínima
e máxima por janela (`domain/portfolio/price_range`). Nada da pessoa é gravado.

- Só com o opt-in de cotações: é a rota que decide; sem ele, nem o cache é lido (vale o custo,
  igual à série de valor). Com ele, completa o que falta no cache como a série faz (a série
  inteira de cada ativo, igual para todos) e só os **códigos** vão ao provedor.
- Os ativos são os abertos na carteira em uso (na moeda pedida) e os da lista de acompanhamento
  da pessoa (na mesma moeda). Ativo vendido não entra: não é oportunidade.
- Um ativo sem nenhum fechamento (código novo, provedor sem resposta) fica de fora; a janela
  recusada por histórico curto ou possível desdobramento sai com o motivo.
- Até `MAX_RANGE_TICKERS` ativos por pedido.
"""

import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Protocol

from carteira.application.price_history import PriceStore, closes_for
from carteira.domain.errors import DomainError
from carteira.domain.ledger import LedgerEntry
from carteira.domain.market import PriceHistoryProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.position import build_portfolio
from carteira.domain.portfolio.price_range import WINDOWS, Unavailable, WindowRange, price_ranges

MAX_RANGE_TICKERS = 150


class TooManyRangeAssetsError(DomainError):
    """Mais ativos do que o limite do pedido."""


class WatchedRow(Protocol):
    @property
    def ticker(self) -> str: ...

    @property
    def currency(self) -> str: ...


class LedgerSource(Protocol):
    def list_ledger(self, user_id: uuid.UUID) -> list[LedgerEntry]: ...


class WatchSource(Protocol):
    def list_rows(self, user_id: uuid.UUID) -> Sequence[WatchedRow]: ...


@dataclass(frozen=True, slots=True)
class RangeSources:
    ledger: LedgerSource
    watchlist: WatchSource
    prices: PriceStore
    history: PriceHistoryProvider


@dataclass(frozen=True, slots=True)
class AssetRanges:
    ticker: str
    windows: list[WindowRange]


def load_price_ranges(
    sources: RangeSources, user_id: uuid.UUID, *, currency: Currency, today: date
) -> list[AssetRanges]:
    """Os ativos da moeda em ordem alfabética, cada um com uma faixa por janela."""
    tickers = sorted(_tickers(sources, user_id, currency))
    if not tickers:
        return []
    if len(tickers) > MAX_RANGE_TICKERS:
        raise TooManyRangeAssetsError(f"A faixa de preço aceita até {MAX_RANGE_TICKERS} ativos.")
    # Um ponto por dia da maior janela: a leitura é um intervalo só, no cache.
    points = [today - timedelta(days=n) for n in range(max(WINDOWS), 0, -1)]
    closes = closes_for(
        sources.prices,
        sources.history,
        dict.fromkeys(tickers, (currency, None)),
        points,
        today,
    )
    found = [(t, price_ranges(closes.get(t, {}), today)) for t in tickers]
    return [
        AssetRanges(ticker, windows)
        for ticker, windows in found
        if any(w.unavailable is not Unavailable.NO_DATA for w in windows)
    ]


def _tickers(sources: RangeSources, user_id: uuid.UUID, currency: Currency) -> set[str]:
    open_now = {
        ticker
        for ticker, position in build_portfolio(
            sources.ledger.list_ledger(user_id)
        ).positions.items()
        if position.total_cost.currency is currency
    }
    watched = {
        row.ticker for row in sources.watchlist.list_rows(user_id) if row.currency == currency.value
    }
    return open_now | watched
