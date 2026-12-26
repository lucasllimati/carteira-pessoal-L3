"""Fechamentos diários do IFIX nas estatísticas públicas da B3 (ADR 0037).

- A B3 devolve um ano por pedido: uma linha por dia do mês, uma coluna por mês, com vírgula
  decimal. Proteções de `b3_http.py` (host fixo, sem cookies, tamanho e prazo).
- `IndexHistoryProvider` entra na frente do provedor de fechamentos: responde só o `^IFIX` e
  passa o resto adiante. O cache é o de sempre (`price_history`), então cada ano fechado é
  pedido uma vez.
- Se um ano falhar, a série toda conta como falha (`None`): guardar com buraco marcaria o
  intervalo como já buscado. Só o nome do índice e o ano saem do computador.
"""

import re
import time
from collections.abc import Callable, Mapping
from datetime import date
from decimal import Decimal

import httpx

from carteira.adapters.market_data.b3_http import download, encoded, load_json, no_cookie_client
from carteira.domain.market import PriceHistoryProvider
from carteira.domain.money import Currency

IFIX = "^IFIX"
FIRST_YEAR = 2010  # a série começa em 30/12/2010
TOTAL_DEADLINE_SECONDS = 20.0
FAILURE_SECONDS = 1_800.0  # com a B3 fora do ar, a tela não espera de novo a cada visita
_PATH = "/indexStatisticsProxy/IndexCall/GetPortfolioDay/"
_VALUE = re.compile(r"\d{1,3}(?:\.\d{3}){0,3},\d{1,4}")
_MONTHS = 12


def _closes_of_year(body: bytes, year: int) -> dict[date, Decimal] | None:
    """Os dias com fechamento, ou `None` fora do formato."""
    try:
        data = load_json(body)
    except ValueError:
        return None
    rows = data.get("results") if isinstance(data, dict) else None
    if not isinstance(rows, list):
        return None
    closes: dict[date, Decimal] = {}
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("day"), int):
            return None
        for month in range(1, _MONTHS + 1):
            raw = row.get(f"rateValue{month}")
            if raw is None:
                continue
            if not isinstance(raw, str) or not _VALUE.fullmatch(raw):
                return None
            try:
                day = date(year, month, row["day"])
            except ValueError:
                return None
            value = Decimal(raw.replace(".", "").replace(",", "."))
            if value > 0:
                closes[day] = value
    return closes


class IndexHistoryProvider:
    """Porta `PriceHistoryProvider`: o IFIX pela B3, os outros pelo provedor dado."""

    def __init__(
        self,
        others: PriceHistoryProvider,
        client: httpx.Client | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._others = others
        self._client = no_cookie_client(client)
        self._clock = clock
        self._failed_at: float | None = None

    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]:
        rest = {ticker: asked for ticker, asked in requests.items() if ticker != IFIX}
        found = self._others.daily_closes(rest) if rest else {}
        if IFIX in requests:
            _, start, end = requests[IFIX]
            found = {**found, IFIX: self._ifix_or_wait(start, end)}
        return found

    def _ifix_or_wait(self, start: date, end: date) -> dict[date, Decimal] | None:
        now = self._clock()
        if self._failed_at is not None and now - self._failed_at < FAILURE_SECONDS:
            return None
        closes = self._ifix(start, end)
        self._failed_at = self._clock() if closes is None else None
        return closes

    def _ifix(self, start: date, end: date) -> dict[date, Decimal] | None:
        deadline = self._clock() + TOTAL_DEADLINE_SECONDS
        closes: dict[date, Decimal] = {}
        for year in range(max(start.year, FIRST_YEAR), end.year + 1):
            params: dict[str, object] = {"index": "IFIX", "language": "pt-br", "year": str(year)}
            body = download(
                self._client, _PATH + encoded(params), deadline=deadline, clock=self._clock
            )
            values = None if body is None else _closes_of_year(body, year)
            if values is None:
                return None
            closes.update(values)
        return {day: value for day, value in closes.items() if start <= day <= end}
