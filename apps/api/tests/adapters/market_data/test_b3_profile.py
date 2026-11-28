"""Setor e segmento das empresas pelas rotas públicas da B3 (transporte simulado, sem
rede; respostas sintéticas no formato da B3)."""

import base64
import json

import httpx
import pytest

from carteira.adapters.market_data.b3_profile import B3ProfileProvider
from carteira.domain.portfolio.profile import Industry


def payload(request: httpx.Request) -> dict[str, object]:
    return json.loads(base64.b64decode(request.url.path.rsplit("/", 1)[1]))  # type: ignore[no-any-return]


def b3(
    *,
    cvm: object = "1234",
    classification: object = "Financeiro / Holdings Diversificadas / Holdings Diversificadas",
    issuer: str = "ABCD",
):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if "GetListedSupplementCompany" in request.url.path:
            code = payload(request)["issuingCompany"]
            return httpx.Response(200, json=[{"code": code, "codeCVM": cvm, "cashDividends": []}])
        return httpx.Response(
            200,
            json={"issuingCompany": issuer, "industryClassification": classification},
        )

    return B3ProfileProvider(httpx.Client(transport=httpx.MockTransport(handler))), seen


def test_sector_and_segment_of_a_company() -> None:
    provider, seen = b3()

    fetched = provider.industries(["ABCD"])

    assert fetched.found == {
        "ABCD": Industry("Financeiro", "Holdings Diversificadas", "Holdings Diversificadas")
    }
    assert fetched.failed == []
    assert payload(seen[1]) == {"codeCVM": "1234", "language": "pt-br"}
    assert all("cookie" not in r.headers for r in seen)


@pytest.mark.parametrize(
    "options",
    [
        {"cvm": "12a4"},
        {"cvm": None},
        {"cvm": "1" * 12},
        {"classification": "Financeiro / Holdings"},
        {"classification": "Financeiro /  / Holdings"},
        {"classification": "Fin\nanceiro / Holdings / Holdings"},
        {"classification": "x" * 70 + " / a / b"},
        {"classification": None},
        {"issuer": "ZZZZ"},
    ],
)
def test_strange_answers_become_failures(options: dict[str, object]) -> None:
    provider, _ = b3(**options)  # type: ignore[arg-type]

    fetched = provider.industries(["ABCD"])

    assert (fetched.found, fetched.failed) == ({}, ["ABCD"])


@pytest.mark.parametrize("code", ["abcd", "ABC", "AB/D", "../x"])
def test_only_four_letter_codes_leave_the_computer(code: str) -> None:
    provider, seen = b3()

    provider.industries([code])

    assert seen == []


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_answers_are_reused_for_a_day() -> None:
    clock = Clock()
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if "GetListedSupplementCompany" in request.url.path:
            return httpx.Response(200, json=[{"code": "ABCD", "codeCVM": "1234"}])
        return httpx.Response(
            200, json={"issuingCompany": "ABCD", "industryClassification": "A / B / C"}
        )

    provider = B3ProfileProvider(httpx.Client(transport=httpx.MockTransport(handler)), clock=clock)

    provider.industries(["ABCD"])
    clock.now += 86_399
    provider.industries(["ABCD"])
    clock.now += 2
    provider.industries(["ABCD"])

    assert len(seen) == 4  # duas chamadas por busca, só na primeira e na terceira


def test_a_code_left_out_by_the_deadline_is_not_kept_as_a_failure() -> None:
    clock = Clock()
    seen: list[httpx.Request] = []

    def slow(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        clock.now += 46  # passa do prazo total de 45 s
        return httpx.Response(200, json=[{"code": "ABCD", "codeCVM": "1234"}])

    provider = B3ProfileProvider(httpx.Client(transport=httpx.MockTransport(slow)), clock=clock)

    first = provider.industries(["ABCD"])
    again = provider.industries(["ABCD"])

    assert first.failed == again.failed == ["ABCD"]
    assert len(seen) == 2


def test_a_failure_waits_ten_minutes() -> None:
    clock = Clock()
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(429)

    provider = B3ProfileProvider(httpx.Client(transport=httpx.MockTransport(handler)), clock=clock)

    provider.industries(["ABCD"])
    clock.now += 599
    provider.industries(["ABCD"])
    clock.now += 2
    provider.industries(["ABCD"])

    assert len(seen) == 2


def test_at_most_100_codes_per_lookup() -> None:
    provider, seen = b3()
    codes = [f"A{chr(65 + i // 26)}{chr(65 + i % 26)}A" for i in range(120)]

    fetched = provider.industries(codes)

    assert len(seen) == 100 * 2  # supplement e detalhe de cada um
    assert len(fetched.failed) == 120 - len(fetched.found)
