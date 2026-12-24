"""Dia do pagamento dos proventos dos EUA pela Massive (transporte simulado, sem rede)."""

from datetime import date

import httpx
import pytest
from pydantic import SecretStr, ValidationError

from carteira.adapters.market_data.massive import MassivePaymentDateProvider
from carteira.core.config import Settings

SINCE = date(2024, 12, 15)
KEY = "chave-de-teste"


def row(ticker: str, ex: object, paid: object) -> dict[str, object]:
    return {"ticker": ticker, "ex_dividend_date": ex, "pay_date": paid}


def massive(
    answer: object, status: int = 200
) -> tuple[MassivePaymentDateProvider, list[httpx.Request], list[float]]:
    seen: list[httpx.Request] = []
    now = [0.0]

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(status, json=answer)

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return MassivePaymentDateProvider(SecretStr(KEY), client, clock=lambda: now[0]), seen, now


def ok(*rows: object) -> dict[str, object]:
    return {"status": "OK", "results": list(rows)}


def test_one_request_for_all_with_the_key_only_in_the_header() -> None:
    provider, seen, _ = massive(
        ok(row("BRK.B", "2026-12-01", "2026-12-04"), row("ZZZZ", "2026-11-03", "2026-11-03"))
    )

    found = provider.payment_dates(["ZZZZ", "BRK-B", "não é código"], SINCE)

    assert found == {
        "BRK-B": {date(2026, 12, 1): date(2026, 12, 4)},
        "ZZZZ": {date(2026, 11, 3): date(2026, 11, 3)},
    }
    [request] = seen
    assert request.url.host == "api.massive.com"
    assert dict(request.url.params) == {
        "ticker.any_of": "BRK.B,ZZZZ",
        "ex_dividend_date.gte": "2024-12-15",
        "fields": "ticker,ex_dividend_date,pay_date",
        "limit": "5000",
    }
    assert request.headers["authorization"] == f"Bearer {KEY}"
    assert KEY not in str(request.url)


def test_doubtful_rows_are_left_out() -> None:
    provider, _, _ = massive(
        ok(
            row("ZZZZ", "2026-12-01", "2026-12-04"),
            row("ZZZZ", "2026-09-01", "2026-09-04"),  # dois pagamentos na mesma data-ex
            row("ZZZZ", "2026-09-01", "2026-09-10"),
            row("ZZZZ", "2026-08-03", "2026-08-01"),  # pago antes da data-ex
            row("ZZZZ", "2024-12-20", "2026-12-20"),  # mais de um ano depois
            row("ZZZZ", "2026-07-01", None),
            row("ZZZZ", "01/06/2026", "2026-06-04"),
            row("OTHR", "2026-12-01", "2026-12-04"),  # não foi pedido
            row("ZZZZ", "9999-12-31", "9999-12-31"),
            {"ticker": ["ZZZZ"]},
            {"ticker": {}},
            "lixo",
        )
    )

    assert provider.payment_dates(["ZZZZ"], SINCE) == {
        "ZZZZ": {
            date(2026, 12, 1): date(2026, 12, 4),
            date(9999, 12, 31): date(9999, 12, 31),
        }
    }


@pytest.mark.parametrize(
    ("answer", "status"),
    [
        ({"status": "ERROR", "error": "API Key was not provided"}, 401),
        ({"status": "ERROR"}, 429),
        ({"status": "ERROR"}, 200),
        ({"status": "OK", "results": "x"}, 200),
        ([1], 200),
    ],
)
def test_a_failure_is_empty_and_waits_a_minute(answer: object, status: int) -> None:
    provider, seen, now = massive(answer, status)

    assert provider.payment_dates(["ZZZZ"], SINCE) == {}
    assert provider.payment_dates(["ZZZZ"], SINCE) == {}
    assert len(seen) == 1
    now[0] = 61.0
    provider.payment_dates(["ZZZZ"], SINCE)
    assert len(seen) == 2


def test_a_good_answer_is_kept_for_an_hour_and_nothing_asked_means_no_request() -> None:
    provider, seen, now = massive(ok())

    assert provider.payment_dates([], SINCE) == {}
    assert not seen
    for moment in (0.0, 3_599.0):
        now[0] = moment
        assert provider.payment_dates(["ZZZZ"], SINCE) == {}
    assert len(seen) == 1


def test_the_key_is_trimmed_and_must_fit_a_header() -> None:
    settings = Settings(_env_file=None, massive_api_key=SecretStr(f" {KEY}\n"))  # type: ignore[call-arg]
    assert settings.massive_api_key.get_secret_value() == KEY

    with pytest.raises(ValidationError) as refused:
        Settings(_env_file=None, massive_api_key=SecretStr("chavé"))  # type: ignore[call-arg]
    assert "chavé" not in str(refused.value)
