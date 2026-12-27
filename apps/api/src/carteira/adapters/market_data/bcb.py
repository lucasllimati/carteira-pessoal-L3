"""Séries do SGS (Sistema Gerenciador de Séries) do Banco Central: CDI diário (série 12,
ADR 0005), Selic diária (série 11, ADR 0020), IPCA mensal (série 433, ADR 0015)
e PTAX de venda do dólar (série 1, ADR 0016).

- Só sai o código da série e o intervalo de datas: nenhum dado da pessoa (ADR 0005).
- `trust_env=False` (proxy e .netrc do ambiente ignorados), sem redirect, User-Agent
  genérico, timeout curto e resposta lida em stream até MAX_RESPONSE_BYTES.
- A resposta é validada: lista de {"data": "dd/mm/aaaa", "valor": "0.050788"}, datas
  dentro do intervalo pedido e taxa entre 0 e 1% ao dia. Qualquer problema vira "sem
  dado" (dict vazio): a comparação simplesmente não aparece.
- Intervalos longos são pedidos em blocos de até 5 anos (o SGS limita séries diárias
  a 10 anos por consulta), até MAX_PARALLEL_REQUESTS ao mesmo tempo, somando todas as
  séries: cada bloco leva uns 2 s para sair, e em fila eram 10 s por série. Um
  mesmo intervalo recente não é pedido de novo antes de RETRY_SECONDS (o CDI do dia só sai
  no dia útil seguinte); falha ou resposta vazia vale só FAILED_RETRY_SECONDS.
"""

import json
import logging
import time
from collections import OrderedDict
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from decimal import Decimal, InvalidOperation
from threading import Lock

import httpx

from carteira.adapters.watched_http import WatchedTransport
from carteira.domain.calendar import YearMonth

logger = logging.getLogger(__name__)

SGS_CDI_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.12/dados"
SGS_SELIC_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.11/dados"
SGS_IPCA_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.433/dados"
SGS_PTAX_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.1/dados"
SGS_PTAX_BUY_URL = "https://api.bcb.gov.br/dados/serie/bcdata.sgs.10813/dados"
PTAX_RANGE = (Decimal("0.5"), Decimal(100))  # reais por dólar; fora disso é resposta errada
IPCA_RANGE = (Decimal(-5), Decimal(5))  # % ao mês; o IPCA desde 1995 ficou bem dentro
MAX_RESPONSE_BYTES = 512_000
MAX_DAILY_RATE = Decimal(1)  # % ao dia
CHUNK_DAYS = 5 * 365
RETRY_SECONDS = 6 * 3600
FAILED_RETRY_SECONDS = 10 * 60  # falha passa logo: não deixa todos sem dado por horas
# Prazo total de uma busca em blocos (o timeout de 5 s vale por operação): o pedido da
# pessoa não fica preso esperando o Banco Central. O que não coube não é lembrado como
# falha; o próximo pedido tenta.
TOTAL_DEADLINE_SECONDS = 10.0
MEMO_MAX_ENTRIES = 256
MAX_PARALLEL_REQUESTS = 6
_USER_AGENT = "Mozilla/5.0 (compatible)"


# Um para todas as séries: o Banco Central nunca recebe mais que isto de uma vez.
_POOL = ThreadPoolExecutor(max_workers=MAX_PARALLEL_REQUESTS, thread_name_prefix="bcb")


class _InvalidResponseError(ValueError):
    """Resposta fora do formato esperado."""


class _SgsProvider:
    """Uma série do SGS: endereço, faixa válida de valor e o nome para o log."""

    _URL = SGS_CDI_URL
    _RANGE = (Decimal(0), MAX_DAILY_RATE)
    _NAME = "cdi"
    _MONTHLY = False

    def __init__(
        self, client: httpx.Client | None = None, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._clock = clock
        self._client = client or httpx.Client(
            timeout=httpx.Timeout(5.0, pool=1.0),
            headers={"User-Agent": _USER_AGENT, "Accept": "application/json"},
            follow_redirects=False,
            trust_env=False,
            transport=WatchedTransport(),
        )
        self._memo: OrderedDict[tuple[date, date], tuple[float, dict[date, Decimal]]] = (
            OrderedDict()
        )
        self._lock = Lock()

    def _series(self, start: date, end: date) -> dict[date, Decimal]:
        # Blocos fixos a partir do início (a chave do cache não muda com o fim), pedidos do
        # mais recente para o mais antigo: se o prazo acabar, falta o passado distante, que
        # a comparação dispensa, e não os meses recentes.
        chunks: list[tuple[date, date]] = []
        chunk_start = start
        while chunk_start <= end:
            chunk_end = min(end, chunk_start + timedelta(days=CHUNK_DAYS))
            chunks.append((chunk_start, chunk_end))
            chunk_start = chunk_end + timedelta(days=1)
        if len(chunks) == 1:
            return dict(self._chunk(*chunks[0]))
        deadline = self._clock() + TOTAL_DEADLINE_SECONDS
        rates: dict[date, Decimal] = {}
        pending = [
            _POOL.submit(self._chunk_before, deadline, low, high) for low, high in reversed(chunks)
        ]
        for found in pending:
            rates.update(found.result())
        return rates

    def _chunk_before(self, deadline: float, start: date, end: date) -> dict[date, Decimal]:
        """O bloco, se o prazo não acabou enquanto ele esperava a vez."""
        if self._clock() > deadline:
            logger.debug("%s fetch stopped at the total deadline", self._NAME)
            return {}
        return self._chunk(start, end)

    def _chunk(self, start: date, end: date) -> dict[date, Decimal]:
        key = (start, end)
        now = self._clock()
        with self._lock:
            cached = self._memo.get(key)
        if cached is not None:
            wait = RETRY_SECONDS if cached[1] else FAILED_RETRY_SECONDS
            if now - cached[0] < wait:
                return cached[1]
        try:
            rates = self._fetch(start, end)
        except Exception as exc:
            logger.debug("%s fetch failed: %s", self._NAME, type(exc).__name__)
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
        with self._client.stream("GET", self._URL, params=params) as response:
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
        # Série mensal: o SGS data o mês no dia 1º, mesmo pedindo a partir do meio dele.
        first = start.replace(day=1) if self._MONTHLY else start
        return _parse(bytes(body), first, end, self._RANGE)


class BcbCdiProvider(_SgsProvider):
    """CDI diário (% ao dia), entre 0 e 1%."""

    def daily_cdi(self, start: date, end: date) -> dict[date, Decimal]:
        return self._series(start, end)


class BcbSelicProvider(_SgsProvider):
    """Selic diária (% ao dia), entre 0 e 1%."""

    _URL = SGS_SELIC_URL
    _NAME = "selic"

    def daily_selic(self, start: date, end: date) -> dict[date, Decimal]:
        return self._series(start, end)


class BcbIpcaProvider(_SgsProvider):
    """IPCA mensal (% no mês, pode ser negativo), pelo mês de referência."""

    _URL = SGS_IPCA_URL
    _RANGE = IPCA_RANGE
    _NAME = "ipca"
    _MONTHLY = True

    def monthly_ipca(self, start: date, end: date) -> dict[YearMonth, Decimal]:
        return {YearMonth.from_date(day): rate for day, rate in self._series(start, end).items()}


class BcbPtaxProvider(_SgsProvider):
    """PTAX de venda do dólar (reais por dólar), só nos dias úteis publicados."""

    _URL = SGS_PTAX_URL
    _RANGE = PTAX_RANGE
    _NAME = "ptax"

    def usd_sell(self, start: date, end: date) -> dict[date, Decimal]:
        return self._series(start, end)


class BcbPtaxBuyProvider(_SgsProvider):
    """PTAX de compra do dólar (série 10813): imposto pago no exterior (Lei 14.754, art. 4º)."""

    _URL = SGS_PTAX_BUY_URL
    _RANGE = PTAX_RANGE
    _NAME = "ptax_buy"

    def usd_buy(self, start: date, end: date) -> dict[date, Decimal]:
        return self._series(start, end)


def _reject_constant(name: str) -> object:
    raise _InvalidResponseError(name)


def _parse(
    body: bytes, start: date, end: date, valid: tuple[Decimal, Decimal]
) -> dict[date, Decimal]:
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
        if not rate.is_finite() or not valid[0] <= rate < valid[1]:
            raise _InvalidResponseError("rate out of range")
        rates[day] = rate
    return rates
