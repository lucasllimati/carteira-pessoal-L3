"""IPCA por grupo do IBGE (ADR 0061), com respostas inventadas e sem rede."""

import json
from decimal import Decimal
from typing import Any

import httpx
import pytest

from carteira.adapters.market_data.ibge import IbgePriceProvider, parse
from carteira.domain.finance.price_inflation import PriceGroup

CODES = ("7169", "7170", "7445", "7486", "7558", "7625", "7660", "7712", "7766", "7786")


def answer(value: str = "1.5", codes: tuple[str, ...] = CODES) -> list[dict[str, Any]]:
    return [
        {
            "id": variable,
            "resultados": [
                {
                    "classificacoes": [{"categoria": {code: "Grupo"}}],
                    "series": [{"serie": {"202611": value}}],
                }
                for code in codes
            ],
        }
        for variable in ("63", "66", "2265")
    ]


def test_every_group_with_month_year_and_weight() -> None:
    found = parse(json.dumps(answer()).encode())
    assert str(found.month) == "2026-11"
    assert set(found.groups) == set(PriceGroup)
    assert found.groups[PriceGroup.FOOD].year_pct == Decimal("1.5")


@pytest.mark.parametrize(
    "body", [answer("..."), answer("NaN"), answer("5000"), answer(codes=CODES[:-1]), [], {}]
)
def test_an_incomplete_or_odd_answer_is_refused(body: object) -> None:
    with pytest.raises((ValueError, KeyError, TypeError)):
        parse(json.dumps(body).encode())


def test_once_a_day_and_a_failure_keeps_the_good_answer() -> None:
    now = [1.0]
    replies = [httpx.Response(200, json=answer()), httpx.Response(500), httpx.Response(200)]
    asked: list[httpx.Request] = []

    def reply(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return replies[len(asked) - 1]

    provider = IbgePriceProvider(
        httpx.Client(transport=httpx.MockTransport(reply)), clock=lambda: now[0]
    )
    first = provider.latest()
    assert first is not None
    assert provider.latest() is first
    assert len(asked) == 1
    now[0] += 90_000
    assert provider.latest() is first
    assert provider.latest() is first
    assert len(asked) == 2
    assert asked[0].url.host == "servicodados.ibge.gov.br"
