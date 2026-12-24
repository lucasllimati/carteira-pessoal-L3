"""Dia do pagamento dos proventos dos EUA pela API da Massive, antiga Polygon (ADR 0025).

- Opcional: só existe com `MASSIVE_API_KEY` (chave gratuita e pessoal de quem administra).
  Sem ela nada sai do computador.
- `GET /stocks/v1/dividends` com todos os ativos num pedido só (o plano gratuito aceita 5
  por minuto e os últimos 2 anos). Saem os códigos e um período igual para todos; nunca
  quantidade, valor nem quando a pessoa começou.
- A chave vai no cabeçalho `Authorization`, nunca na URL (que aparece em log).
- Só o par data-ex → pagamento é usado; o valor continua sendo o do histórico do Yahoo.
  Mesma data-ex com pagamentos diferentes, data fora do formato, pagamento antes da data-ex
  ou mais de um ano depois: a linha não vale.
- Mesmas proteções de `b3_http` (host fixo, sem cookies, proxy nem redirecionamento, até
  2 MB). Resposta boa vale 1 hora; falha espera 1 minuto. Nunca lança.
"""

import json
import logging
import re
import time
from collections.abc import Callable, Collection
from datetime import date, timedelta
from urllib.parse import urlencode

import httpx
from pydantic import SecretStr

from carteira.adapters.market_data.b3_http import HEADERS, TimedCache, download, no_cookie_client

logger = logging.getLogger(__name__)

BASE_URL = "https://api.massive.com"
MAX_TICKERS = 100
MAX_ROWS = 5000
MAX_DELAY = timedelta(days=366)
TOTAL_DEADLINE_SECONDS = 15.0
CACHE_SECONDS = 3_600.0
FAILURE_SECONDS = 60.0
_TICKER = re.compile(r"[A-Z][A-Z0-9.\-]{0,11}")

type _Found = dict[str, dict[date, date]]


class MassivePaymentDateProvider:
    def __init__(
        self,
        key: SecretStr,
        client: httpx.Client | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._key = key
        self._client = no_cookie_client(client)
        self._clock = clock
        self._cache: TimedCache[tuple[tuple[str, ...], date], _Found] = TimedCache(
            ok_seconds=CACHE_SECONDS, failed_seconds=FAILURE_SECONDS, clock=clock, max_items=200
        )

    def payment_dates(self, tickers: Collection[str], since: date) -> dict[str, dict[date, date]]:
        """Por ativo, data-ex → dia do pagamento. Vazio quando a Massive não respondeu."""
        # Classe de ação: "BRK-B" no Yahoo, "BRK.B" aqui.
        asked = {t.replace("-", "."): t for t in sorted(tickers) if _TICKER.fullmatch(t)}
        wanted = tuple(sorted(asked))[:MAX_TICKERS]
        if not wanted:
            return {}
        cached, found = self._cache.get((wanted, since))
        if not cached:
            found = self._fetch(wanted, since)
            self._cache.put((wanted, since), found)
        return {asked[ticker]: days for ticker, days in (found or {}).items()}

    def _fetch(self, wanted: tuple[str, ...], since: date) -> _Found | None:
        query = urlencode(
            {
                "ticker.any_of": ",".join(wanted),
                "ex_dividend_date.gte": since.isoformat(),
                "fields": "ticker,ex_dividend_date,pay_date",
                "limit": MAX_ROWS,
            }
        )
        body = download(
            self._client,
            f"/stocks/v1/dividends?{query}",
            deadline=self._clock() + TOTAL_DEADLINE_SECONDS,
            clock=self._clock,
            base_url=BASE_URL,
            headers={**HEADERS, "Authorization": f"Bearer {self._key.get_secret_value()}"},
        )
        found = None if body is None else _parse(body, frozenset(wanted))
        if found is None:
            logger.warning("massive payment dates failed")
        return found


def _parse(body: bytes, wanted: frozenset[str]) -> _Found | None:
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        return None
    rows = (
        data.get("results", []) if isinstance(data, dict) and data.get("status") == "OK" else None
    )
    if not isinstance(rows, list):
        return None
    days: dict[str, dict[date, set[date]]] = {}
    for row in rows[:MAX_ROWS]:
        ticker = row.get("ticker") if isinstance(row, dict) else None
        if not isinstance(ticker, str) or ticker not in wanted:
            continue
        ex, paid = _day(row.get("ex_dividend_date")), _day(row.get("pay_date"))
        if ex is None or paid is None or not timedelta(0) <= paid - ex <= MAX_DELAY:
            continue
        days.setdefault(ticker, {}).setdefault(ex, set()).add(paid)
    return {
        ticker: {ex: next(iter(paid)) for ex, paid in found.items() if len(paid) == 1}
        for ticker, found in days.items()
    }


def _day(raw: object) -> date | None:
    try:
        return date.fromisoformat(raw) if isinstance(raw, str) else None
    except ValueError:
        return None
