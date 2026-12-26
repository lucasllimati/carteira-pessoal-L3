"""IFIX pelas estatísticas da B3 (transporte simulado, respostas no formato da B3)."""

import base64
import json
from collections.abc import Callable, Mapping
from datetime import date
from decimal import Decimal

import httpx
import pytest

from carteira.adapters.market_data.b3_index import FAILURE_SECONDS, IFIX, IndexHistoryProvider
from carteira.domain.money import Currency

BRL = Currency.BRL
Asked = Mapping[str, tuple[Currency, date, date]]


class Others:
    """O provedor de sempre: guarda o que recebeu."""

    def __init__(self) -> None:
        self.asked: list[str] = []

    def daily_closes(self, requests: Asked) -> dict[str, dict[date, Decimal] | None]:
        self.asked += list(requests)
        return {ticker: {date(2025, 1, 2): Decimal(7)} for ticker in requests}


def row(day: int, **months: str | None) -> dict[str, object]:
    return {"day": day, **{f"rateValue{n}": months.get(f"m{n}") for n in range(1, 13)}}


def b3(
    years: dict[int, object], clock: Callable[[], float] = lambda: 0.0
) -> tuple[IndexHistoryProvider, Others, list[dict[str, str]]]:
    seen: list[dict[str, str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.host.endswith(".b3.com.br")
        asked = json.loads(base64.b64decode(request.url.path.rsplit("/", 1)[1]))
        seen.append(asked)
        rows = years.get(int(asked["year"]))
        return httpx.Response(500) if rows is None else httpx.Response(200, json={"results": rows})

    others = Others()
    client = httpx.Client(transport=httpx.MockTransport(handler))
    return IndexHistoryProvider(others, client, clock=clock), others, seen


def test_the_years_become_one_series_inside_the_period() -> None:
    provider, others, seen = b3(
        {
            2024: [row(29, m2="3.000,10"), row(30, m12="3.100,00")],
            2025: [row(2, m1="3.123,45", m2="999,9"), row(3, m1="0,00")],
        }
    )

    found = provider.daily_closes({IFIX: (BRL, date(2024, 6, 1), date(2025, 1, 31))})

    assert found == {
        IFIX: {date(2024, 12, 30): Decimal("3100.00"), date(2025, 1, 2): Decimal("3123.45")}
    }
    assert others.asked == []
    assert seen == [
        {"index": "IFIX", "language": "pt-br", "year": year} for year in ("2024", "2025")
    ]


def test_only_the_ifix_is_asked_here_and_the_rest_goes_on() -> None:
    provider, others, seen = b3({2025: [row(2, m1="3.000,00")]})
    period = (BRL, date(2025, 1, 1), date(2025, 1, 31))

    found = provider.daily_closes({"^BVSP": period, IFIX: period})

    assert set(found) == {"^BVSP", IFIX}
    assert others.asked == ["^BVSP"]
    provider.daily_closes({"^BVSP": period})
    assert len(seen) == 1


def test_the_index_did_not_exist_before_2010() -> None:
    provider, _, seen = b3({2010: [row(30, m12="1.000,00")]})

    provider.daily_closes({IFIX: (BRL, date(2000, 1, 1), date(2010, 12, 31))})

    assert [asked["year"] for asked in seen] == ["2010"]


@pytest.mark.parametrize(
    "rows",
    [
        None,
        "texto",
        ["texto"],
        [{"day": "2", "rateValue1": "3.000,00"}],
        [row(31, m2="3.000,00")],
        [row(2, m1="3000.00")],
        [row(2, m1="-3.000,00")],
    ],
)
def test_a_bad_year_drops_the_whole_series(rows: object) -> None:
    provider, _, _ = b3({2024: [row(2, m1="3.000,00")], 2025: rows})

    found = provider.daily_closes({IFIX: (BRL, date(2024, 1, 1), date(2025, 12, 31))})

    assert found == {IFIX: None}  # um buraco no cache contaria como já buscado


def test_after_a_failure_it_waits_before_asking_again() -> None:
    now = [0.0]
    years: dict[int, object] = {}
    provider, _, seen = b3(years, clock=lambda: now[0])
    asked: Asked = {IFIX: (BRL, date(2025, 1, 1), date(2025, 12, 31))}

    assert provider.daily_closes(asked) == {IFIX: None}
    years[2025] = [row(2, m1="3.000,00")]
    first = len(seen)
    assert provider.daily_closes(asked) == {IFIX: None}
    assert len(seen) == first
    now[0] = FAILURE_SECONDS + 1
    assert provider.daily_closes(asked) == {IFIX: {date(2025, 1, 2): Decimal("3000.00")}}
