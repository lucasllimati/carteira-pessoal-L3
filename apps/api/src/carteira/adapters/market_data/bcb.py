"""CDI diário da série 12 do SGS (Sistema Gerenciador de Séries) do Banco Central.

- Só sai o código da série e o intervalo de datas: nenhum dado da pessoa (ADR 0005).
- `trust_env=False` (proxy e .netrc do ambiente ignorados), sem redirect, User-Agent
  genérico, timeout curto e resposta lida em stream até MAX_RESPONSE_BYTES.
- A resposta é validada: lista de {"data": "dd/mm/aaaa", "valor": "0.050788"}, datas
  dentro do intervalo pedido e taxa entre 0 e 1% ao dia. Qualquer problema vira "sem
  dado" (dict vazio): a comparação simplesmente não aparece.
- Intervalos longos são pedidos em blocos de até 5 anos (o SGS limita séries diárias
  a 10 anos por consulta). Um mesmo intervalo recente não é pedido de novo antes de
  RETRY_SECONDS (o CDI do dia só sai no dia útil seguinte).
"""

import json
import logging
import time
from collections import OrderedDict
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from threading import Lock

import httpx

logger = logging.getLogger(__name__)

SGS_CDI_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.12/dados"
MAX_RESPONSE_BYTES = 512_000
MAX_DAILY_RATE = Decimal(1)  # % ao dia
CHUNK_DAYS = 5 * 365
RETRY_SECONDS = 6 * 3600
MEMO_MAX_ENTRIES = 256
_USER_AGENT = "Mozilla/5.0 (compatible)"


class _InvalidResponseError(ValueError):
    """Resposta fora do formato esperado."""


class BcbCdiProvider:
    def __init__(self, client: httpx.Client | None = None) -> None:
        self._client = client or httpx.Client(
            timeout=httpx.Timeout(5.0, pool=1.0),
            headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
            follow_redirects=False,
            trust_env=False,
        )
        self._memo: OrderedDict[tuple[date, date], tuple[float, dict[date, Decimal]]] = (
            OrderedDict()
        )
        self._lock = Lock()

    def daily_cdi(self, start: date, end: date) -> dict[date, Decimal]:
        rates: dict[date, Decimal] = {}
        chunk_start = start
        while chunk_start <= end:
            chunk_end = min(end, chunk_start + timedelta(days=CHUNK_DAYS))
            rates.update(self._chunk(chunk_start, chunk_end))
            chunk_start = chunk_end + timedelta(days=1)
        return rates

    def _chunk(self, start: date, end: date) -> dict[date, Decimal]:
        key = (start, end)
        now = time.monotonic()
        with self._lock:
            cached = self._memo.get(key)
        if cached is not None and now - cached[0] < RETRY_SECONDS:
            return cached[1]
        try:
            rates = self._fetch(start, end)
        except Exception as exc:
            logger.debug("cdi fetch failed: %s", type(exc).__name__)
            rates = {}
        with self._lock:
            self._memo[key] = (now, rates)
            self._memo.move_to_end(key)
            while len(self._memo) > MEMO_MAX_ENTRIES:
                self._memo.popitem(last=False)
        return rates

    def _fetch(self, start: date, end: date) -> dict[date, Decimal]:
        params = {
            "formato": "json",
            "dataInicial": start.strftime("%d/%m/%Y"),
            "dataFinal": end.strftime("%d/%m/%Y"),
        }
        with self._client.stream("GET", SGS_CDI_URL, params=params) as response:
            if response.status_code != httpx.codes.OK:
                return {}
            declared = response.headers.get("content-length", "")
            if declared.isdigit() and int(declared) > MAX_RESPONSE_BYTES:
                return {}
            body = bytearray()
            for chunk in response.iter_bytes():
                body.extend(chunk)
                if len(body) > MAX_RESPONSE_BYTES:
                    return {}
        return _parse(bytes(body), start, end)


def _reject_constant(name: str) -> object:
    raise _InvalidResponseError(name)


def _parse(body: bytes, start: date, end: date) -> dict[date, Decimal]:
    items = json.loads(body, parse_float=Decimal, parse_constant=_reject_constant)
    if not isinstance(items, list):
        raise _InvalidResponseError("not a list")
    rates: dict[date, Decimal] = {}
    for item in items:
        if not isinstance(item, dict):
            raise _InvalidResponseError("item")
        day = datetime.strptime(str(item["data"]), "%d/%m/%Y").date()  # noqa: DTZ007 - só a data
        try:
            rate = Decimal(str(item["valor"]).replace(",", "."))
        except InvalidOperation:
            raise _InvalidResponseError("valor") from None
        if not start <= day <= end:
            raise _InvalidResponseError("date out of range")
        if not rate.is_finite() or not Decimal(0) <= rate < MAX_DAILY_RATE:
            raise _InvalidResponseError("rate out of range")
        rates[day] = rate
    return rates
