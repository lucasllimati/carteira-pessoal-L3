"""Setor e segmento pela busca do Yahoo (transporte simulado, sem rede)."""

import httpx
import pytest

from carteira.adapters.market_data.yahoo_profile import YahooProfileProvider
from carteira.domain.money import Currency
from carteira.domain.portfolio.profile import Industry


def yahoo(rows: list[dict[str, object]] | None = None, status: int = 200):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        symbol = request.url.params["q"]
        answer = (
            rows
            if rows is not None
            else [
                {"symbol": "OTHER", "sector": "Energy", "industry": "Uranium"},
                {"symbol": symbol, "sector": "Technology", "industry": "Consumer Electronics"},
            ]
        )
        return httpx.Response(status, json={"quotes": answer})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return YahooProfileProvider(client), seen


def test_sector_and_segment_in_portuguese_by_the_same_symbol() -> None:
    provider, seen = yahoo()

    fetched = provider.companies({"AAPL34": Currency.BRL, "AAPL": Currency.USD})

    same = Industry(
        "Tecnologia da Informação", "Tecnologia da Informação", "Eletrônicos de Consumo"
    )
    assert fetched.found == {"AAPL34": same, "AAPL": same}
    assert sorted(r.url.params["q"] for r in seen) == ["AAPL", "AAPL34.SA"]
    assert all(r.url.host == "query1.finance.yahoo.com" for r in seen)
    assert all("cookie" not in r.headers for r in seen)


def test_an_untranslated_segment_stays_in_english_and_dashes_are_plain() -> None:
    provider, _ = yahoo([{"symbol": "O", "sector": "Real Estate", "industry": "REIT\u2014Retail"}])
    weird, _ = yahoo([{"symbol": "X", "sector": "Industrials", "industry": "New Thing"}])

    assert provider.companies({"O": Currency.USD}).found["O"].segment == "Varejo"
    assert weird.companies({"X": Currency.USD}).found["X"].segment == "New Thing"


@pytest.mark.parametrize(
    "rows",
    [
        [],
        [{"symbol": "VOO", "sector": None, "industry": None}],  # ETF: sem setor
        [{"symbol": "VOO", "sector": "Planet", "industry": "Semiconductors"}],
        [{"symbol": "VOO", "sector": "Technology", "industry": "Fin\nance"}],
        [{"symbol": "VOO", "sector": "Technology", "industry": "x" * 80}],
        ["not a row"],
    ],
)
def test_strange_answers_become_failures(rows: list[dict[str, object]]) -> None:
    provider, _ = yahoo(rows)

    fetched = provider.companies({"VOO": Currency.USD})

    assert (fetched.found, fetched.failed) == ({}, ["VOO"])


def test_http_errors_are_failures_and_wait() -> None:
    provider, seen = yahoo(status=429)

    assert provider.companies({"NVDA": Currency.USD}).failed == ["NVDA"]
    provider.companies({"NVDA": Currency.USD})
    assert len(seen) == 1  # falha guardada por 10 minutos


@pytest.mark.parametrize("ticker", ["../x", "AB CD", "a" * 13, ""])
def test_only_codes_leave_the_computer(ticker: str) -> None:
    provider, seen = yahoo()

    assert provider.companies({ticker: Currency.USD}).found == {}
    assert seen == []


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_an_answer_without_a_sector_is_kept_for_a_day() -> None:
    """Fundo, cripto ou código que o Yahoo não conhece: a resposta vale, não é falha de rede,
    então não volta ao Yahoo a cada visita depois de 10 minutos."""
    clock = Clock()
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json={"quotes": []})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    provider = YahooProfileProvider(client, clock=clock)

    assert provider.companies({"QQQZ11": Currency.BRL}).failed == ["QQQZ11"]
    clock.now += 86_399
    provider.companies({"QQQZ11": Currency.BRL})
    assert len(seen) == 1
    clock.now += 2
    provider.companies({"QQQZ11": Currency.BRL})
    assert len(seen) == 2
