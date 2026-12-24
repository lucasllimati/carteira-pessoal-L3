"""Variação do preço e pontos do gráfico pequeno de cada ativo aberto na carteira.

As regras de acesso são as da faixa de preço (`application/price_ranges`): só com o opt-in de
cotações (a rota decide), só os códigos vão ao provedor, só vale o cache que chega até
`SETTLE_DAYS` antes de hoje e até `MAX_RANGE_TICKERS` ativos por pedido. Nada é gravado sobre
a pessoa. A lista de acompanhamento não entra: a tela é a de Posições.
"""

import uuid
from datetime import date, timedelta

from carteira.application.price_history import PriceStore, closes_for
from carteira.application.price_ranges import (
    MAX_RANGE_TICKERS,
    LedgerSource,
    TooManyRangeAssetsError,
    fresh_tickers,
    open_tickers,
)
from carteira.domain.market import PriceHistoryProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.price_range import HISTORY_SLACK_DAYS
from carteira.domain.portfolio.price_trend import TREND_WINDOWS, PriceTrend, price_trend


def load_price_trends(
    source: LedgerSource,
    prices: PriceStore,
    history: PriceHistoryProvider,
    user_id: uuid.UUID,
    *,
    currency: Currency,
    chart: int,
    today: date,
) -> dict[str, PriceTrend]:
    """Código → variações e pontos, em ordem alfabética; sem preço conhecido, fica de fora."""
    tickers = sorted(open_tickers(source, user_id, currency))
    if not tickers:
        return {}
    if len(tickers) > MAX_RANGE_TICKERS:
        raise TooManyRangeAssetsError(f"O gráfico de preços aceita até {MAX_RANGE_TICKERS} ativos.")
    days = max(*TREND_WINDOWS, chart) + HISTORY_SLACK_DAYS
    closes = closes_for(
        prices,
        history,
        dict.fromkeys(tickers, (currency, None)),
        [today - timedelta(days=n) for n in range(days, 0, -1)],
        today,
    )
    fresh = fresh_tickers(prices, tickers, currency, today)
    found = {t: price_trend(closes.get(t, {}), today, chart=chart) for t in tickers if t in fresh}
    return {ticker: trend for ticker, trend in found.items() if trend is not None}
