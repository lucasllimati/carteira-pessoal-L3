"""Proventos anunciados pelas rotas públicas do site da B3, com transporte simulado (sem
rede). As respostas são sintéticas, no formato da B3."""

import base64
import json
from datetime import date
from decimal import Decimal
from fractions import Fraction

import httpx
import pytest

from carteira.adapters.market_data.b3_income import B3IncomeProvider
from carteira.domain.income import IncomeKind
from carteira.domain.income_auto import AnnouncementFetch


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


# --- desdobros, grupamentos e bonificações (ADR 0031) ---------------------------------


def stock(isin: str, label: str, factor: str, com: str, *, issued: str | None = None) -> object:
    return {
        "assetIssued": isin if issued is None else issued,
        "isinCode": isin,
        "label": label,
        "factor": factor,
        "lastDatePrior": com,
        "approvedOn": "01/12/2025",
        "remarks": "",
    }


def events_of(*items: object) -> AnnouncementFetch:
    company = [{**COMPANY[0], "stockDividends": list(items)}]
    b3, _ = provider(lambda request: httpx.Response(200, json=company))
    return b3.announcements(companies=["ABCD"], funds=[])


def test_stock_events_come_with_the_ratio_and_the_ex_date() -> None:
    fetched = events_of(
        stock("BRABCDACNPR1", "BONIFICACAO", "2,00000000000", "18/12/2025"),
        stock("BRABCDACNPR1", "DESDOBRAMENTO", "900,00000000000", "19/12/2025"),
        stock("BRABCDACNOR4", "GRUPAMENTO", "0,10000000000", "24/05/2024"),
    )
    assert [(e.ticker, e.ex_date, e.ratio, e.kind.value, e.sure) for e in fetched.events] == [
        ("ABCD4", date(2025, 12, 19), Fraction("1.02"), "bonus", True),
        ("ABCD4", date(2025, 12, 22), Fraction(10), "split", True),  # sexta → segunda
        ("ABCD3", date(2024, 5, 27), Fraction(1, 10), "reverse_split", True),
    ]
    assert fetched.events_failed == []


def test_a_factor_with_a_thousands_dot_is_read() -> None:
    """Grupamento e desdobro do mesmo dia: 50 viram 1 e 1 vira 50 (4.900% a mais)."""
    fetched = events_of(
        stock("BRABCDACNPR1", "DESDOBRAMENTO", "4.900,00000000000", "08/06/2009"),
        stock("BRABCDACNPR1", "GRUPAMENTO", "0,02000000000", "08/06/2009"),
    )
    assert fetched.events_failed == []
    assert [(e.kind.value, e.ratio) for e in fetched.events] == [
        ("split", Fraction(50)),
        ("reverse_split", Fraction(1, 50)),
    ]


def test_events_that_do_not_change_this_asset_are_left_out() -> None:
    fetched = events_of(
        stock("BRABCDACNOR4", "BONIFICACAO", "25,0", "22/03/2002", issued="BRABCDACNPR1"),
        stock("BRABCDR14OR8", "RESG TOTAL RV", "100,0", "06/07/2012", issued=""),
        stock("BRABCDA0NOR9", "BONIFICACAO", "20,0", "17/06/1996", issued=""),
    )
    assert (fetched.events, fetched.events_failed, fetched.failed) == ([], [], [])


@pytest.mark.parametrize(
    "bad",
    [
        stock("BRABCDACNPR1", "BONIFICACAO", "-2,0", "18/12/2025"),
        stock("BRABCDACNPR1", "BONIFICACAO", "2,0", "31/02/2025"),
        stock("BRABCDACNPR1", "DESDOBRAMENTO", "49.00,0", "18/12/2025"),
        stock("BRABCDACNPR1", "GRUPAMENTO", "10,0", "18/12/2025"),
        "texto",
    ],
)
def test_a_strange_event_fails_the_events_but_not_the_income(bad: object) -> None:
    fetched = events_of(bad)
    assert (fetched.events, fetched.events_failed, fetched.failed) == ([], ["ABCD"], [])
    assert len(fetched.announcements) == 2


def test_too_many_events_of_one_code_are_refused() -> None:
    """Cada data refaz a posição do ativo: uma resposta com mil delas prenderia a API."""
    days = [f"{day:02d}/{month:02d}/2024" for month in (1, 3) for day in range(1, 27)]
    events = [stock("BRABCDACNPR1", "BONIFICACAO", "2,00000000000", day) for day in days]
    assert len(events_of(*events[:50]).events) == 50
    refused = events_of(*events[:51])
    assert (refused.events, refused.events_failed, refused.failed) == ([], ["ABCD"], [])


def test_an_old_event_of_the_asset_is_ignored() -> None:
    fetched = events_of(stock("BRABCDACNPR1", "BONIFICACAO", "20,0", "17/06/1996"))
    assert (fetched.events, fetched.events_failed) == ([], [])


def offer(**changes: str) -> dict[str, str]:
    return {
        "assetIssued": "BRABCDACNPR1",
        "isinCode": "BRABCDACNPR1",
        "label": "SUBSCRICAO",
        "percentage": "5,72196793400",
        "priceUnit": "17,64000000000",
        "tradingPeriod": "31/12/9999 a 01/09/2026",
        "subscriptionDate": "04/09/2026",
        "lastDatePrior": "04/08/2026",
        "approvedOn": "29/07/2026",
        "remarks": "",
        **changes,
    }


def offers_of(*items: object) -> AnnouncementFetch:
    company = [{**COMPANY[0], "subscriptions": list(items)}]
    b3, _ = provider(lambda request: httpx.Response(200, json=company))
    return b3.announcements(companies=["ABCD"], funds=[])


def test_subscription_offers_come_with_price_share_and_deadline() -> None:
    fetched = offers_of(offer())
    [found] = fetched.offers
    assert (found.ticker, found.com_date, found.last_day) == (
        "ABCD4",
        date(2026, 8, 4),
        date(2026, 9, 4),
    )
    assert (found.price, found.percentage) == (Decimal("17.64"), Decimal("5.721967934"))
    assert fetched.events_failed == []


def test_offers_of_another_paper_or_without_a_deadline_are_left_out() -> None:
    fetched = offers_of(
        offer(assetIssued="BRABCDN05OR2"), offer(subscriptionDate="31/12/9999"), offer(label="X")
    )
    assert (fetched.offers, fetched.events_failed) == ([], [])


@pytest.mark.parametrize(
    "changes",
    [{"priceUnit": "abc"}, {"percentage": "0"}, {"subscriptionDate": "01/08/2026"}],
)
def test_a_strange_offer_is_told_without_losing_the_income(changes: dict[str, str]) -> None:
    fetched = offers_of(offer(**changes))
    assert (fetched.offers, fetched.events_failed) == ([], ["ABCD"])
    assert len(fetched.announcements) == 2
