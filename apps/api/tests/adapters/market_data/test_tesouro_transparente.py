"""Preços do Tesouro Transparente com transporte simulado (sem rede) e golden file
sintético em `fixtures/tesouro/`."""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import httpx
import pytest

from carteira.adapters.market_data import tesouro_transparente as tt
from carteira.adapters.market_data.tesouro_transparente import (
    HEADER,
    InvalidTreasuryFileError,
    TesouroTransparenteProvider,
    parse_prices,
)
from carteira.domain.fixed_income import TreasuryBond

FIXTURES = Path(__file__).resolve().parents[2] / "fixtures" / "tesouro"
GOLDEN = (FIXTURES / "precos-sintetico.csv").read_bytes()
TODAY = date(2026, 12, 8)


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def provider(
    handler: object, clock: Clock | None = None, today: date = TODAY
) -> tuple[TesouroTransparenteProvider, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)  # type: ignore[operator]

    client = httpx.Client(transport=httpx.MockTransport(wrapped))
    built = TesouroTransparenteProvider(client, clock=clock or Clock(), today=lambda: today)
    return built, seen


def ok(body: bytes) -> object:
    return lambda _request: httpx.Response(200, content=body)


def test_golden_file_keeps_the_latest_day_of_each_bond() -> None:
    expected = json.loads((FIXTURES / "precos-sintetico.expected.json").read_text("utf-8"))
    today = date.fromisoformat(expected["today"])
    prices = parse_prices(iter(GOLDEN.decode().splitlines()), today).prices
    got = sorted(
        (
            {
                "bond": p.bond.value,
                "maturity": p.maturity.isoformat(),
                "base_date": p.base_date.isoformat(),
                "redemption_price": str(p.redemption_price),
                "redemption_rate": None if p.redemption_rate is None else str(p.redemption_rate),
            }
            for p in prices.values()
        ),
        key=lambda item: (item["bond"], item["maturity"]),
    )
    assert got == expected["prices"]


def test_history_keeps_the_last_published_day_of_each_month() -> None:
    rows = [
        "Tesouro Prefixado;01/01/2029;30/10/2026;14,0;14,1;700,00;690,00;690,00",
        "Tesouro Prefixado;01/01/2029;03/11/2026;14,0;14,1;700,00;691,00;691,00",
        "Tesouro Prefixado;01/01/2029;30/11/2026;14,0;14,1;700,00;699,50;699,50",
        "Tesouro Prefixado;01/01/2029;27/11/2026;14,0;14,1;700,00;698,00;698,00",
        "Tesouro Prefixado;01/01/2029;01/12/2026;14,0;14,1;700,00;0,00;0,00",  # sem recompra
        "Tesouro Selic;01/03/2029;30/11/2026;0,07;0,08;20000,00;19000,00;19000,00",
    ]
    built, seen = provider(ok("\n".join([tt.HEADER, *rows]).encode()))
    key = (TreasuryBond.PREFIXED, date(2029, 1, 1))

    assert built.history(key) == []  # sozinha não busca nada
    assert seen == []
    built.prices()

    assert built.history(key) == [
        (date(2026, 10, 30), Decimal("690.00")),
        (date(2026, 11, 30), Decimal("699.50")),
    ]
    assert built.history((TreasuryBond.IPCA, date(2035, 5, 15))) == []
    assert len(seen) == 1


def test_the_purchase_rate_is_kept_only_while_there_is_a_price_to_buy() -> None:
    rows = [
        "Tesouro IPCA+;15/05/2035;30/10/2026;7,40;7,52;2400,00;2380,00;2380,00",
        "Tesouro IPCA+;15/05/2035;30/11/2026;7,21;7,33;2420,00;2400,00;2400,00",
        "Tesouro Prefixado;01/01/2029;30/11/2026;14,0;14,1;0,00;699,50;699,50",
    ]
    built, _ = provider(ok("\n".join([tt.HEADER, *rows]).encode()))
    ipca = (TreasuryBond.IPCA, date(2035, 5, 15))
    prefixed = (TreasuryBond.PREFIXED, date(2029, 1, 1))
    prices = built.prices()

    assert prices[ipca].purchase_rate == Decimal("7.21")
    assert prices[ipca].purchase_price == Decimal("2420.00")
    assert prices[prefixed].purchase_rate is None
    assert prices[prefixed].purchase_price is None
    assert [rate for _, rate in built.rate_history(ipca)] == [Decimal("7.40"), Decimal("7.21")]
    assert built.rate_history(prefixed) == []


def test_provider_downloads_the_public_file_without_any_personal_data() -> None:
    built, seen = provider(ok(GOLDEN))
    prices = built.prices()
    assert prices[(TreasuryBond.PREFIXED, date(2029, 1, 1))].redemption_price == Decimal("763.32")
    assert len(seen) == 1
    assert str(seen[0].url) == tt.CSV_URL
    assert seen[0].url.query == b""
    assert "cookie" not in {k.lower() for k in seen[0].headers}


def test_result_is_cached_for_the_day() -> None:
    built, seen = provider(ok(GOLDEN))
    built.prices()
    built.prices()
    assert len(seen) == 1


def test_a_new_day_downloads_again() -> None:
    seen: list[httpx.Request] = []
    today = [TODAY]

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, content=GOLDEN)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    built = TesouroTransparenteProvider(client, clock=Clock(), today=lambda: today[0])
    built.prices()
    today[0] = date(2026, 12, 9)
    built.prices()
    assert len(seen) == 2


def test_failure_waits_before_trying_again_and_keeps_the_good_result() -> None:
    clock = Clock()
    responses = iter([httpx.Response(200, content=GOLDEN), httpx.Response(500)])
    today = [TODAY]
    client = httpx.Client(transport=httpx.MockTransport(lambda _r: next(responses)))
    built = TesouroTransparenteProvider(client, clock=clock, today=lambda: today[0])
    good = built.prices()
    today[0] = date(2026, 12, 9)
    assert built.prices() == good  # falhou, mas o resultado bom fica
    clock.now += 60
    assert built.prices() == good  # sem nova busca antes de 10 minutos


@pytest.mark.parametrize(
    "body",
    [
        b"",
        b"<html>erro</html>",
        HEADER.encode() + b"\n",  # sem linhas
        HEADER.encode() + b"\nTesouro Selic;01/03/2029;07/12/2026;0,07;0,08;1;NaN;1\n",
        HEADER.encode() + b"\nTesouro Selic;01/03/2029;07/12/2026;0,07;0,08;1;-5,00;1\n",
        HEADER.encode() + b"\nTesouro Selic;01/03/2029;07/12/2026;0,07;0,08;1;99999999,00;1\n",
        HEADER.encode() + b"\nTesouro Selic;01/03/2029;07/12/2026;0,07;900,00;1;10,00;1\n",
        HEADER.encode() + b"\nTesouro Selic;01/03/2029;31/02/2026;0,07;0,08;1;10,00;1\n",
        HEADER.encode() + b"\nTesouro Selic;01/03/2029;07/12/2030;0,07;0,08;1;10,00;1\n",
        HEADER.encode() + b"\nTesouro Selic;01/03/2029;07/12/2026;0,07\n",
        HEADER.encode() + b"\nTesouro Selic;01/03/2029;07/12/2026;0,07;0,08;1;1" + b"0" * 600,
    ],
)
def test_hostile_or_broken_files_give_no_prices(body: bytes) -> None:
    built, _ = provider(ok(body))
    assert built.prices() == {}


def test_declared_too_large_is_refused_before_reading() -> None:
    built, _ = provider(
        lambda _r: httpx.Response(
            200, content=GOLDEN, headers={"content-length": str(tt.MAX_BYTES + 1)}
        )
    )
    assert built.prices() == {}


def test_compressed_response_is_refused() -> None:
    built, _ = provider(
        lambda _r: httpx.Response(200, content=GOLDEN, headers={"content-encoding": "gzip"})
    )
    assert built.prices() == {}


def test_body_over_the_limit_is_cut(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tt, "MAX_BYTES", 100)
    built, _ = provider(ok(GOLDEN))
    assert built.prices() == {}


def test_too_many_rows_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tt, "MAX_ROWS", 2)
    with pytest.raises(InvalidTreasuryFileError):
        parse_prices(iter(GOLDEN.decode().splitlines()), TODAY)


def test_too_many_months_are_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(tt, "MAX_MONTHLY_POINTS", 2)
    with pytest.raises(InvalidTreasuryFileError, match="meses"):
        parse_prices(iter(GOLDEN.decode().splitlines()), date(2026, 12, 8))


def test_network_error_and_redirect_give_no_prices() -> None:
    def boom(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("down")

    built, _ = provider(boom)
    assert built.prices() == {}
    built, _ = provider(
        lambda _r: httpx.Response(302, headers={"location": "https://example.invalid/"})
    )
    assert built.prices() == {}


def test_deadline_stops_a_slow_download() -> None:
    clock = Clock()

    def slow(_request: httpx.Request) -> httpx.Response:
        def chunks() -> object:
            for line in GOLDEN.splitlines(keepends=True):
                clock.now += 30
                yield line

        return httpx.Response(200, content=chunks())  # type: ignore[arg-type]

    built, _ = provider(slow, clock)
    assert built.prices() == {}
