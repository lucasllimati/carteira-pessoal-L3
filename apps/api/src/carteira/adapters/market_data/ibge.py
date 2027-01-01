"""IPCA por grupo de gasto na API de agregados do IBGE, tabela 7060 (ADR 0061).

- Pedido fixo: a tabela, as três variáveis, os nove grupos, o índice geral e o último mês.
  Nenhum dado da pessoa sai.
- As mesmas travas das outras fontes (`b3_http`): host fixo, sem cookies, proxy nem
  redirecionamento, resposta limitada.
- Uma consulta por dia; falha espera uma hora e não apaga a resposta boa.
"""

import json
import time
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from threading import Lock

import httpx

from carteira.adapters.market_data.b3_http import CALL_TIMEOUT_SECONDS, download, no_cookie_client
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.price_inflation import GroupPrices, OfficialPrices, PriceGroup

BASE_URL = "https://servicodados.ibge.gov.br"
_GROUPS = {
    "7169": PriceGroup.GENERAL,
    "7170": PriceGroup.FOOD,
    "7445": PriceGroup.HOUSING,
    "7486": PriceGroup.HOUSEHOLD,
    "7558": PriceGroup.CLOTHING,
    "7625": PriceGroup.TRANSPORT,
    "7660": PriceGroup.HEALTH,
    "7712": PriceGroup.PERSONAL,
    "7766": PriceGroup.EDUCATION,
    "7786": PriceGroup.COMMUNICATION,
}
_MONTH, _WEIGHT, _YEAR = "63", "66", "2265"
PATH = (
    f"/api/v3/agregados/7060/periodos/-1/variaveis/{_MONTH}%7C{_WEIGHT}%7C{_YEAR}"
    f"?localidades=N1%5Ball%5D&classificacao=315%5B{','.join(_GROUPS)}%5D"
)
_LIMIT = Decimal(1000)  # % em 12 meses; acima disso a resposta está errada
_DAY_SECONDS, _RETRY_SECONDS = 86_400.0, 3_600.0


def _number(raw: object) -> Decimal:
    try:
        value = Decimal(str(raw))
    except InvalidOperation:
        raise ValueError("valor") from None
    if not value.is_finite() or abs(value) >= _LIMIT:
        raise ValueError("valor")
    return value


def parse(body: bytes) -> OfficialPrices:
    """Todos os grupos nas três variáveis, no mesmo mês; qualquer falta é erro."""
    found: dict[str, dict[PriceGroup, Decimal]] = {}
    months: set[str] = set()
    for variable in json.loads(body, parse_float=Decimal):
        for result in variable["resultados"]:
            [code] = result["classificacoes"][0]["categoria"]
            [(month, value)] = result["series"][0]["serie"].items()
            months.add(month)
            if group := _GROUPS.get(code):
                found.setdefault(str(variable["id"]), {})[group] = _number(value)
    [month] = months
    return OfficialPrices(
        YearMonth.parse(f"{month[:4]}-{month[4:]}"),
        {
            group: GroupPrices(found[_MONTH][group], found[_YEAR][group], found[_WEIGHT][group])
            for group in _GROUPS.values()
        },
    )


class IbgePriceProvider:
    def __init__(
        self, client: httpx.Client | None = None, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._client = no_cookie_client(client)
        self._clock = clock
        self._lock = Lock()
        self._found: OfficialPrices | None = None
        self._next = 0.0

    def latest(self) -> OfficialPrices | None:
        with self._lock:
            now = self._clock()
            if now < self._next:
                return self._found
            body = download(
                self._client,
                PATH,
                deadline=now + CALL_TIMEOUT_SECONDS,
                clock=self._clock,
                base_url=BASE_URL,
            )
            try:
                self._found = parse(body or b"")
                self._next = now + _DAY_SECONDS
            except (ValueError, KeyError, TypeError, IndexError, AttributeError):
                self._next = now + _RETRY_SECONDS
            return self._found
