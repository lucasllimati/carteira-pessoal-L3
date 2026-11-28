"""Proventos anunciados pelas rotas públicas do site da B3, com transporte simulado (sem
rede). As respostas são sintéticas, no formato da B3."""

import base64
import json
from datetime import date
from decimal import Decimal

import httpx
import pytest

from carteira.adapters.market_data.b3_income import B3IncomeProvider
from carteira.domain.income import IncomeKind


def item(
    isin: str, label: str, rate: str, com: str, pay: str, *, approved: str = ""
) -> dict[str, str]:
    return {
        "assetIssued": isin,
        "isinCode": isin,
        "label": label,
        "rate": rate,
        "lastDatePrior": com,
        "paymentDate": pay,
        "approvedOn": approved,
        "relatedTo": "",
        "remarks": "",
    }


COMPANY = [
    {
        "code": "ABCD",
        "cashDividends": [
            item(
                "BRABCDACNPR1",
                "JRS CAP PROPRIO",
                "0,02424250000",
                "13/02/2026",
                "02/03/2026",
                approved="20/01/2026",
            ),
            item(
                "BRABCDACNOR4",
                "DIVIDENDO",
                "0,10000000000",
                "13/02/2026",
                "02/03/2026",
                approved="20/01/2026",
            ),
            item("BRABCDACNPR1", "AMORTIZAÇÃO", "1,00000000000", "13/02/2026", "02/03/2026"),
            item("BRABCDDBS001", "DIVIDENDO", "0,5", "13/02/2026", "02/03/2026"),  # debênture
            item("BRABCDACNPR1", "DIVIDENDO", "0,05", "13/02/2026", ""),  # sem pagamento
        ],
    }
]
FUND = {
    "code": "WXYZ",
    "cashDividends": [
        item(
            "BRWXYZCTF001",
            "RENDIMENTO",
            "1,17000000000",
            "30/10/2026",
            "16/11/2026",
            approved="30/10/2026",
        ),
        item("BRWXYZR26M11", "RENDIMENTO", "1,17000000000", "30/10/2026", "16/11/2026"),  # recibo
    ],
}


def provider(handler: object) -> tuple[B3IncomeProvider, list[httpx.Request]]:
    seen: list[httpx.Request] = []

    def wrapped(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)  # type: ignore[operator, no-any-return]

    return B3IncomeProvider(httpx.Client(transport=httpx.MockTransport(wrapped))), seen


def payload(request: httpx.Request) -> dict[str, object]:
    encoded = request.url.path.rsplit("/", 1)[1]
    return json.loads(base64.b64decode(encoded))  # type: ignore[no-any-return]


def answer(request: httpx.Request) -> httpx.Response:
    if "fundsProxy" in request.url.path:
        return httpx.Response(200, json=FUND)
    return httpx.Response(200, json=COMPANY)


def test_announcements_of_companies_and_funds() -> None:
    b3, seen = provider(answer)

    fetched = b3.announcements(companies=["ABCD"], funds=["WXYZ"])

    found = {
        (a.ticker, a.kind, a.rate, a.com_date, a.pay_date, a.approved_on)
        for a in fetched.announcements
    }
    assert found == {
        (
            "ABCD4",
            IncomeKind.JCP,
            Decimal("0.02424250000"),
            date(2026, 2, 13),
            date(2026, 3, 2),
            date(2026, 1, 20),
        ),
        (
            "ABCD3",
            IncomeKind.DIVIDEND,
            Decimal("0.10000000000"),
            date(2026, 2, 13),
            date(2026, 3, 2),
            date(2026, 1, 20),
        ),
        (
            "WXYZ11",
            IncomeKind.FII_INCOME,
            Decimal("1.17000000000"),
            date(2026, 10, 30),
            date(2026, 11, 16),
            date(2026, 10, 30),
        ),
    }
    assert fetched.ignored == 4  # amortização, debênture, sem pagamento e recibo
    assert fetched.failed == []
    sent = sorted(json.dumps(payload(r), sort_keys=True) for r in seen)
    assert sent == [
        json.dumps({"cnpj": "0", "identifierFund": "WXYZ", "typeFund": 7}, sort_keys=True),
        json.dumps({"issuingCompany": "ABCD", "language": "pt-br"}, sort_keys=True),
    ]
    assert all("cookie" not in r.headers for r in seen)


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(500),
        httpx.Response(200, content=b"<html>manutencao</html>"),
        httpx.Response(200, json={"cashDividends": "nao-e-lista"}),
        httpx.Response(
            200,
            json=[
                {
                    "cashDividends": [
                        item("BRABCDACNPR1", "DIVIDENDO", "abc", "13/02/2026", "02/03/2026")
                    ]
                }
            ],
        ),
        httpx.Response(
            200,
            json=[
                {
                    "cashDividends": [
                        item("BRABCDACNPR1", "DIVIDENDO", "0,1", "31/02/2026", "02/03/2026")
                    ]
                }
            ],
        ),
        httpx.Response(
            200,
            json=[
                {
                    "cashDividends": [
                        item("BRABCDACNPR1", "DIVIDENDO", "0,1", "13/03/2026", "02/03/2026")
                    ]
                }
            ],
        ),
        httpx.Response(
            200,
            json=[
                {
                    "cashDividends": [
                        item("BRABCDACNPR1", "DIVIDENDO", "99999999", "13/02/2026", "02/03/2026")
                    ]
                }
            ],
        ),
        httpx.Response(200, content=b"[" * 5000),
        httpx.Response(200, content=b"x" * 3_000_000),
    ],
)
def test_hostile_or_broken_answers_become_failures(response: httpx.Response) -> None:
    b3, _ = provider(lambda _: response)

    fetched = b3.announcements(companies=["ABCD"], funds=[])

    assert fetched.announcements == []
    assert fetched.failed == ["ABCD"]


def test_another_companys_isin_is_ignored() -> None:
    other = [
        {"cashDividends": [item("BRZZZZACNPR1", "DIVIDENDO", "0,1", "13/02/2026", "02/03/2026")]}
    ]
    b3, _ = provider(lambda _: httpx.Response(200, json=other))

    fetched = b3.announcements(companies=["ABCD"], funds=[])

    assert (fetched.announcements, fetched.ignored) == ([], 1)


@pytest.mark.parametrize("code", ["abcd", "ABC", "ABCDE", "AB/D", "../x"])
def test_only_four_letter_codes_leave_the_computer(code: str) -> None:
    b3, seen = provider(answer)

    fetched = b3.announcements(companies=[code], funds=[code])

    assert seen == []
    assert fetched.announcements == []


def test_at_most_100_codes_per_lookup() -> None:
    b3, seen = provider(lambda _: httpx.Response(200, json=[{"cashDividends": []}]))
    codes = [f"A{chr(65 + i // 26)}{chr(65 + i % 26)}A" for i in range(120)]

    fetched = b3.announcements(companies=codes, funds=[])

    assert len(seen) == 100
    assert len(fetched.failed) == 20


def test_json_wrapped_in_a_string_is_read() -> None:
    """A B3 às vezes devolve o JSON codificado duas vezes (uma string com o JSON)."""
    wrapped = json.dumps(json.dumps(COMPANY)).encode()
    b3, _ = provider(lambda _: httpx.Response(200, content=wrapped))

    fetched = b3.announcements(companies=["ABCD"], funds=[])

    assert len(fetched.announcements) == 2
    assert fetched.failed == []


def test_a_malformed_line_out_of_scope_does_not_fail_the_code() -> None:
    """Amortização ou recibo com campo estranho: ignorado, e o resto do código vale."""
    answers = [
        {
            "cashDividends": [
                item("BRABCDACNPR1", "AMORTIZAÇÃO", "abc", "31/02/2026", "xx"),
                item("BRABCDR01M11", "DIVIDENDO", "abc", "", ""),
                item("BRABCDACNPR1", "DIVIDENDO", "0,1", "13/02/2026", "02/03/2026"),
            ]
        }
    ]
    b3, _ = provider(lambda _: httpx.Response(200, json=answers))

    fetched = b3.announcements(companies=["ABCD"], funds=[])

    assert (len(fetched.announcements), fetched.ignored, fetched.failed) == (1, 2, [])


def test_too_many_items_in_one_answer_is_a_failure() -> None:
    many = [
        item("BRABCDACNPR1", "DIVIDENDO", "0,1", "13/02/2026", "02/03/2026") for _ in range(1001)
    ]
    b3, _ = provider(lambda _: httpx.Response(200, json=[{"cashDividends": many}]))

    fetched = b3.announcements(companies=["ABCD"], funds=[])

    assert fetched.failed == ["ABCD"]


def test_the_reference_uses_the_normalized_rate() -> None:
    b3, _ = provider(answer)

    fetched = b3.announcements(companies=["ABCD"], funds=[])

    refs = sorted(a.source_ref for a in fetched.announcements)
    assert refs == [
        "BRABCDACNOR4|2026-02-13|2026-03-02|dividendo|0.1",
        "BRABCDACNPR1|2026-02-13|2026-03-02|jcp|0.0242425",
    ]


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def test_answers_are_reused_for_an_hour() -> None:
    clock = Clock()
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return answer(request)

    b3 = B3IncomeProvider(httpx.Client(transport=httpx.MockTransport(handler)), clock=clock)

    b3.announcements(companies=["ABCD"], funds=[])
    clock.now += 3599
    again = b3.announcements(companies=["ABCD"], funds=[])
    clock.now += 2
    b3.announcements(companies=["ABCD"], funds=[])

    assert len(again.announcements) == 2
    assert len(seen) == 2


def test_a_failure_waits_ten_minutes_before_asking_again() -> None:
    clock = Clock()
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(429)

    b3 = B3IncomeProvider(httpx.Client(transport=httpx.MockTransport(handler)), clock=clock)

    first = b3.announcements(companies=["ABCD"], funds=[])
    clock.now += 599
    second = b3.announcements(companies=["ABCD"], funds=[])
    clock.now += 2
    b3.announcements(companies=["ABCD"], funds=[])

    assert first.failed == second.failed == ["ABCD"]
    assert len(seen) == 2


def test_no_cookie_is_kept_and_the_client_is_generic() -> None:
    """Duas buscas em sequência (sem paralelismo nem cache): o cookie da primeira
    resposta nunca volta na segunda, e o jar fica vazio."""

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=COMPANY, headers={"set-cookie": "track=1; Path=/"})

    b3, seen = provider(handler)

    b3.announcements(companies=["ABCD"], funds=[])
    b3.announcements(companies=["EFGH"], funds=[])

    assert len(seen) == 2
    assert all("cookie" not in r.headers for r in seen)
    assert len(b3._client.cookies.jar) == 0
    assert {r.headers["user-agent"] for r in seen} == {"Mozilla/5.0 (compatible)"}
    assert {r.headers["accept-encoding"] for r in seen} == {"identity"}


def test_a_compressed_answer_is_refused() -> None:
    """`Accept-Encoding: identity` é só um pedido: resposta comprimida vira falha, sem
    descomprimir (o limite de 2 MB conta o que chega)."""
    import gzip  # noqa: PLC0415

    body = gzip.compress(json.dumps(COMPANY).encode())
    b3, _ = provider(
        lambda _: httpx.Response(200, content=body, headers={"content-encoding": "gzip"})
    )

    fetched = b3.announcements(companies=["ABCD"], funds=[])

    assert (fetched.announcements, fetched.failed) == ([], ["ABCD"])


def test_a_code_left_out_by_the_deadline_is_not_kept_as_a_failure() -> None:
    """Prazo total estourado não é falha da B3: a próxima busca pergunta de novo."""
    clock = Clock()
    seen: list[httpx.Request] = []

    def slow(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        clock.now += 46  # passa do prazo total de 45 s
        return answer(request)

    b3 = B3IncomeProvider(httpx.Client(transport=httpx.MockTransport(slow)), clock=clock)

    first = b3.announcements(companies=["ABCD"], funds=[])
    again = b3.announcements(companies=["ABCD"], funds=[])

    assert first.failed == again.failed == ["ABCD"]
    assert len(seen) == 2
