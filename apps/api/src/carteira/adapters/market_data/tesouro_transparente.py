"""Preços e taxas do Tesouro Direto pelo Tesouro Transparente (ADR 0020).

- Fonte oficial e aberta: o CSV público `PrecoTaxaTesouroDireto.csv` (todo o histórico,
  ~15 MB), baixado **inteiro**. Nada da carteira sai (nem o título nem a quantidade):
  o pedido é sempre o mesmo, para qualquer pessoa.
- Só com o opt-in de cotações (a rota decide; este módulo nunca é chamado sem ele).
- Formato: `;` como separador, vírgula decimal, datas dd/mm/aaaa e o cabeçalho
  `Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;Taxa Venda Manha;
  PU Compra Manha;PU Venda Manha;PU Base Manha`. "PU Venda" é o preço pelo qual o
  Tesouro recompra o título (o resgate antecipado de quem investe).
- Fica o dia mais recente de cada título (tipo + vencimento) e, para o gráfico, o último dia
  publicado de cada mês (o histórico inteiro seriam centenas de milhares de linhas). Tipo
  desconhecido e linha com PU de resgate zerado (título sem recompra naquele dia) são pulados.
- Dos títulos com preço de compra, fica também a taxa de compra (o que o Tesouro paga a quem investe
  hoje), do dia e do fim de cada mês, para a tela Tesouro.
- Proteções: host fixo, User-Agent genérico, sem cookies, proxy nem redirecionamento,
  sem compressão, corpo até 40 MB em streaming, linha até 512 bytes, até 400 mil
  linhas, prazo total de 60 s. Cabeçalho diferente, data inválida ou no futuro, número
  inválido ou fora da faixa: o arquivo inteiro é recusado (melhor nada do que um
  valor errado). A porta nunca lança.
- Cache: o resultado vale até o dia seguinte (o arquivo muda uma vez por dia); a falha
  espera 10 minutos e não apaga um resultado bom. Uma atualização por vez e sem fila:
  quem chega durante o download recebe o resultado anterior (ou nada).
"""

import logging
import threading
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal, InvalidOperation

import httpx

from carteira.adapters.market_data.b3_http import no_cookie_client
from carteira.domain.calendar import YearMonth
from carteira.domain.fixed_income import (
    TreasuryKey,
    TreasuryPrice,
    treasury_bond_from_label,
)

logger = logging.getLogger(__name__)

CSV_URL = (
    "https://www.tesourotransparente.gov.br/ckan/dataset/"
    "df56aa42-484a-4a59-8184-7676580c81e3/resource/"
    "796d2059-14e9-44e3-80c9-2d9e30b405c1/download/PrecoTaxaTesouroDireto.csv"
)
HEADER = (
    "Tipo Titulo;Data Vencimento;Data Base;Taxa Compra Manha;Taxa Venda Manha;"
    "PU Compra Manha;PU Venda Manha;PU Base Manha"
)
MAX_BYTES = 40_000_000
MAX_LINE_BYTES = 512
MAX_ROWS = 400_000
DOWNLOAD_TIMEOUT_SECONDS = 30.0
TOTAL_DEADLINE_SECONDS = 60.0
FAILURE_SECONDS = 600.0
MAX_UNIT_PRICE = Decimal(10_000_000)
RATE_RANGE = (Decimal(-100), Decimal(100))
FIRST_YEAR = 2002
MAX_BONDS = 5_000  # títulos distintos (tipo + vencimento); hoje são poucas centenas
MAX_MONTHLY_POINTS = 100_000  # título x mês; o arquivo de verdade fica em poucos milhares
_COLUMNS = 8
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible)",
    "Accept": "text/csv",
    "Accept-Encoding": "identity",
}

type Prices = dict[TreasuryKey, TreasuryPrice]
type Monthly = dict[TreasuryKey, dict[YearMonth, tuple[date, Decimal]]]


@dataclass(frozen=True, slots=True)
class Published:
    """O que se aproveita do arquivo."""

    prices: Prices = field(default_factory=dict)
    monthly: Monthly = field(default_factory=dict)
    rates: Monthly = field(default_factory=dict)  # taxa de compra no fim de cada mês, em % a.a.


class InvalidTreasuryFileError(ValueError):
    """Arquivo fora do formato esperado: nada dele é usado."""


def _day(raw: str) -> date:
    try:
        parsed = datetime.strptime(raw.strip(), "%d/%m/%Y").date()  # noqa: DTZ007 - só a data
    except ValueError:
        raise InvalidTreasuryFileError("data") from None
    if parsed.year < FIRST_YEAR:
        raise InvalidTreasuryFileError("data antiga")
    return parsed


def _number(raw: str) -> Decimal | None:
    text = raw.strip()
    if not text:
        return None
    if len(text) > 20:  # noqa: PLR2004 - nenhum número válido do arquivo passa disso
        raise InvalidTreasuryFileError("número")
    try:
        value = Decimal(text.replace(".", "").replace(",", "."))
    except InvalidOperation:
        raise InvalidTreasuryFileError("número") from None
    if not value.is_finite():
        raise InvalidTreasuryFileError("número")
    return value


def _check_ranges(price: Decimal | None, rate: Decimal | None) -> None:
    if price is not None and not Decimal(0) <= price < MAX_UNIT_PRICE:
        raise InvalidTreasuryFileError("preço")
    if rate is not None and not RATE_RANGE[0] < rate < RATE_RANGE[1]:
        raise InvalidTreasuryFileError("taxa")


def _keep_month_end(
    months: dict[YearMonth, tuple[date, Decimal]], base: date, price: Decimal
) -> bool:
    """Fica com o dia mais recente do mês; `True` se o mês é novo."""
    month = YearMonth.from_date(base)
    known = months.get(month)
    if known is None or base > known[0]:
        months[month] = (base, price)
    return known is None


def parse_prices(lines: Iterator[str], today: date) -> Published:
    """O dia mais recente de cada título e o fim de cada mês.

    Arquivo estranho → `InvalidTreasuryFileError`."""
    header = next(lines, None)
    if header is None or header.lstrip("﻿").strip() != HEADER:
        raise InvalidTreasuryFileError("cabeçalho")
    prices: Prices = {}
    monthly: Monthly = {}
    rates: Monthly = {}
    points = 0
    latest_allowed = today + timedelta(days=1)
    for count, line in enumerate(lines, start=1):
        if count > MAX_ROWS:
            raise InvalidTreasuryFileError("linhas demais")
        if not line.strip():
            continue
        cells = line.rstrip("\r\n").split(";")
        if len(cells) != _COLUMNS:
            raise InvalidTreasuryFileError("colunas")
        bond = treasury_bond_from_label(cells[0])
        maturity = _day(cells[1])
        base = _day(cells[2])
        if base > latest_allowed or base > maturity:
            raise InvalidTreasuryFileError("data base")
        price = _number(cells[6])
        rate = _number(cells[4])
        _check_ranges(price, rate)
        buy_price, buy_rate = _number(cells[5]), _number(cells[3])
        _check_ranges(buy_price, buy_rate)
        if bond is None or price is None or price == 0:
            continue
        key = (bond, maturity)
        known = prices.get(key)
        if known is None or base > known.base_date:
            prices[key] = TreasuryPrice(
                bond,
                maturity,
                base,
                price,
                rate,
                buy_price or None,
                buy_rate if buy_price else None,
            )
            if len(prices) > MAX_BONDS:
                raise InvalidTreasuryFileError("títulos demais")
        points += _keep_month_end(monthly.setdefault(key, {}), base, price)
        if buy_price and buy_rate is not None:
            _keep_month_end(rates.setdefault(key, {}), base, buy_rate)
        if points > MAX_MONTHLY_POINTS:
            raise InvalidTreasuryFileError("meses demais")
    if not prices:
        raise InvalidTreasuryFileError("vazio")
    return Published(prices, monthly, rates)


class TesouroTransparenteProvider:
    """Porta `TreasuryPriceProvider`: preços do dia mais recente e do fim de cada mês."""

    def __init__(
        self,
        client: httpx.Client | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
        today: Callable[[], date] = lambda: datetime.now(UTC).date(),
    ) -> None:
        self._client = no_cookie_client(client)
        self._clock = clock
        self._today = today
        self._lock = threading.Lock()
        self._published = Published()
        self._stored_on: date | None = None
        self._failed_at: float | None = None

    def prices(self) -> Prices:
        if self._fresh():
            return self._published.prices
        if not self._lock.acquire(blocking=False):
            return self._published.prices  # outra busca está baixando: serve o anterior, sem fila
        try:
            if self._fresh():
                return self._published.prices
            try:
                fetched = self._fetch()
            except Exception as exc:
                logger.warning("tesouro transparente fetch failed: %s", type(exc).__name__)
                self._failed_at = self._clock()
                return self._published.prices  # falha não apaga o resultado bom
            self._published, self._stored_on, self._failed_at = fetched, self._today(), None
            return fetched.prices
        finally:
            self._lock.release()

    def history(self, key: TreasuryKey) -> list[tuple[date, Decimal]]:
        """Fim de cada mês do título, em ordem; só o que já está na memória."""
        return sorted(self._published.monthly.get(key, {}).values())

    def rate_history(self, key: TreasuryKey) -> list[tuple[date, Decimal]]:
        """Taxa de compra no fim de cada mês, em ordem; só o que já está na memória."""
        return sorted(self._published.rates.get(key, {}).values())

    def _fresh(self) -> bool:
        if self._published.prices and self._stored_on == self._today():
            return True
        return self._failed_at is not None and self._clock() - self._failed_at < FAILURE_SECONDS

    def _fetch(self) -> Published:
        deadline = self._clock() + TOTAL_DEADLINE_SECONDS
        timeout = httpx.Timeout(DOWNLOAD_TIMEOUT_SECONDS, pool=2.0)
        with self._client.stream("GET", CSV_URL, headers=_HEADERS, timeout=timeout) as response:
            if response.status_code != httpx.codes.OK:
                raise InvalidTreasuryFileError("http")
            if response.headers.get("content-encoding", "identity") != "identity":
                raise InvalidTreasuryFileError("compressão")
            declared = response.headers.get("content-length", "")
            if declared.isdigit() and int(declared) > MAX_BYTES:
                raise InvalidTreasuryFileError("tamanho")
            return parse_prices(self._lines(response, deadline), self._today())

    def _lines(self, response: httpx.Response, deadline: float) -> Iterator[str]:
        """Linhas do corpo em streaming, com teto de tamanho, de linha e de prazo."""
        size = 0
        pending = b""
        for chunk in response.iter_bytes():  # sem compressão (recusada acima)
            size += len(chunk)
            if size > MAX_BYTES:
                raise InvalidTreasuryFileError("tamanho")
            if self._clock() > deadline:
                raise InvalidTreasuryFileError("prazo")
            pending += chunk
            *complete, pending = pending.split(b"\n")
            for raw in complete:
                yield _decode(raw)
            if len(pending) > MAX_LINE_BYTES:
                raise InvalidTreasuryFileError("linha longa")
        if pending:
            yield _decode(pending)


def _decode(raw: bytes) -> str:
    if len(raw) > MAX_LINE_BYTES:
        raise InvalidTreasuryFileError("linha longa")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw.decode("latin-1")
