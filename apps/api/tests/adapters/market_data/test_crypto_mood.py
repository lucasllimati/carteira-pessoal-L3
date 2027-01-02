"""Índice de medo e ganância (ADR 0064), com respostas inventadas e sem rede."""

import json
from typing import Any

import httpx
import pytest

from carteira.adapters.market_data.crypto_mood import AlternativeMeProvider, parse
from carteira.domain.market_mood import Mood, mood_of

DAY = 86_400
START = 1_798_761_600  # 2027-01-01


def answer(*values: object) -> dict[str, Any]:
    """Do mais novo ao mais antigo, como a fonte manda."""
    return {"data": [{"value": v, "timestamp": str(START - n * DAY)} for n, v in enumerate(values)]}


def test_the_days_come_in_order() -> None:
    found = parse(json.dumps(answer("19", "40")).encode())
    assert [(str(d.day), d.value) for d in found] == [("2026-12-31", 40), ("2027-01-01", 19)]


@pytest.mark.parametrize("body", [answer(), answer("101"), answer("-1"), answer("x"), {}, []])
def test_an_odd_answer_is_refused(body: object) -> None:
    with pytest.raises((ValueError, KeyError, TypeError)):
        parse(json.dumps(body).encode())


def test_once_an_hour_and_a_failure_keeps_the_good_answer() -> None:
    now = [1.0]
    replies = [httpx.Response(200, json=answer("19")), httpx.Response(500)]
    asked: list[httpx.Request] = []

    def reply(request: httpx.Request) -> httpx.Response:
        asked.append(request)
        return replies[len(asked) - 1]

    provider = AlternativeMeProvider(
        httpx.Client(transport=httpx.MockTransport(reply)), clock=lambda: now[0]
    )
    first = provider.days()
    assert [d.value for d in first] == [19]
    assert provider.days() == first
    assert len(asked) == 1
    now[0] += 3_601
    assert provider.days() == first
    assert len(asked) == 2
    assert str(asked[0].url) == "https://api.alternative.me/fng/?limit=365"


@pytest.mark.parametrize(
    ("value", "mood"),
    [
        (0, Mood.EXTREME_FEAR),
        (24, Mood.EXTREME_FEAR),
        (25, Mood.FEAR),
        (47, Mood.NEUTRAL),
        (55, Mood.GREED),
        (76, Mood.EXTREME_GREED),
        (100, Mood.EXTREME_GREED),
    ],
)
def test_the_ranges(value: int, mood: Mood) -> None:
    assert mood_of(value) is mood
