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
    extra: dict[str, object] | None = None,
):
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if "GetListedSupplementCompany" in request.url.path:
            code = payload(request)["issuingCompany"]
            return httpx.Response(200, json=[{"code": code, "codeCVM": cvm, "cashDividends": []}])
        return httpx.Response(
            200,
            json={
                "issuingCompany": issuer,
                "industryClassification": classification,
                **(extra or {}),
            },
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


def test_b3sa_has_a_digit_and_the_lost_commas_come_back() -> None:
    lost = "Petróleo. Gás e Biocombustíveis / Petróleo / Exploração. Refino e Distribuição"
    provider, _ = b3(classification=lost, issuer="B3SA")

    found = provider.industries(["B3SA"]).found["B3SA"]

    assert (found.sector, found.segment) == (
        "Petróleo, Gás e Biocombustíveis",
        "Exploração, Refino e Distribuição",
    )


def search_b3(results: list[dict[str, str]]):
    """O `GetListedSupplementCompany` vem vazio (como em 17/12/2026); a busca responde."""
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if "GetListedSupplementCompany" in request.url.path:
            return httpx.Response(200, content=b"")
        if "GetInitialCompanies" in request.url.path:
            return httpx.Response(200, json={"page": {"totalRecords": 2}, "results": results})
        return httpx.Response(
            200, json={"issuingCompany": "ITSA", "industryClassification": "A / B / C"}
        )

    return B3ProfileProvider(httpx.Client(transport=httpx.MockTransport(handler))), seen


def test_an_empty_supplement_falls_back_to_the_search() -> None:
    provider, seen = search_b3(
        [
            {"issuingCompany": "ETER", "codeCVM": "5762"},
            {"issuingCompany": "ITSA", "codeCVM": "7617"},
        ]
    )

    fetched = provider.industries(["ITSA"])

    assert fetched.found == {"ITSA": Industry("A", "B", "C")}
    assert payload(seen[1]) == {
        "language": "pt-br",
        "pageNumber": 1,
        "pageSize": 20,
        "company": "ITSA",
    }
    assert payload(seen[2]) == {"codeCVM": "7617", "language": "pt-br"}


def test_the_search_only_counts_the_exact_code() -> None:
    provider, seen = search_b3([{"issuingCompany": "IITS", "codeCVM": "900714"}])

    assert provider.industries(["ITSA"]).failed == ["ITSA"]
    assert len(seen) == 2  # sem o detalhe de outra empresa


def test_a_short_abbreviation_keeps_its_dot() -> None:
    provider, _ = b3(classification="Saúde / Serv.Méd. Hospit / Equip. Médicos")

    assert provider.industries(["ABCD"]).found["ABCD"].segment == "Equip. Médicos"


@pytest.mark.parametrize("code", ["abcd", "ABC", "AB/D", "../x", "3ABC"])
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

    assert len(seen) == 4  # complemento e busca, só na primeira e na terceira


def test_at_most_100_codes_per_lookup() -> None:
    provider, seen = b3()
    codes = [f"A{chr(65 + i // 26)}{chr(65 + i % 26)}A" for i in range(120)]

    fetched = provider.industries(codes)

    assert len(seen) == 100 * 2  # supplement e detalhe de cada um
    assert len(fetched.failed) == 120 - len(fetched.found)


def test_cnpj_and_company_name_come_with_the_sector() -> None:
    provider, _ = b3(extra={"cnpj": "11222333000181", "companyName": "  EMPRESA   EXEMPLO S.A. "})

    found = provider.industries(["ABCD"]).found["ABCD"]

    assert (found.cnpj, found.company_name) == ("11222333000181", "EMPRESA EXEMPLO S.A.")


@pytest.mark.parametrize(
    "extra",
    [
        {"cnpj": "11222333000182", "companyName": "Ok\u0000"},
        {"cnpj": 11222333000181, "companyName": 7},
        {"cnpj": "1" * 200, "companyName": "x" * 200},
        {},
    ],
)
def test_a_strange_cnpj_or_name_is_left_out_but_the_sector_stays(
    extra: dict[str, object],
) -> None:
    provider, _ = b3(extra=extra)

    found = provider.industries(["ABCD"]).found["ABCD"]

    assert (found.sector, found.cnpj, found.company_name) == ("Financeiro", None, None)
