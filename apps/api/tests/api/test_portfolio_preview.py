import base64

import pytest
from fastapi.testclient import TestClient

from carteira.api.main import create_app
from carteira.api.routes.portfolio import MAX_UPLOAD_BYTES
from carteira.core.config import AppEnv, Settings

HEADER = "data;ticker;operacao;quantidade;preco;custos"


def make_client(env: AppEnv = AppEnv.LOCAL) -> TestClient:
    settings = Settings(
        _env_file=None,
        app_env=env,
        app_master_key=base64.b64encode(b"k" * 32).decode(),
        app_session_secret="s" * 32,
        postgres_password="db-password",
    )
    return TestClient(create_app(settings))


def upload(client: TestClient, content: bytes, filename: str = "carteira.csv") -> object:
    return client.post(
        "/portfolio/preview",
        files={"file": (filename, content, "text/csv")},
        headers={"x-carteira-client": "web"},
    )


def test_preview_returns_positions_and_realized_sales_as_decimal_strings() -> None:
    content = "\n".join(
        [HEADER, "10/01/2026;ITSA4;compra;100;10,00;10,00", "15/01/2026;ITSA4;venda;40;15,00;4,00"]
    ).encode()

    response = upload(make_client(), content)

    assert response.status_code == 200  # type: ignore[attr-defined]
    body = response.json()  # type: ignore[attr-defined]
    assert body["source"] == "template_csv"
    assert body["trades_read"] == 2
    assert body["errors"] == []
    assert body["positions"] == [
        {
            "ticker": "ITSA4",
            "name": None,
            "quantity": "60",
            "average_cost": "10.10",
            "total_cost": "606.00",
            "currency": "BRL",
            "market_price": None,
            "market_value": None,
            "unrealized_profit": None,
            "unrealized_pct": None,
            "day_change_pct": None,
            "price_vs_average_pct": None,
            "quote_as_of": None,
            "weight_pct": "100.00",
            "asset_class": "acoes",
            "custom_class": None,
            "brokers": [],
            "broker_split": [],
            "cost_pending": False,
            "income_received": "0.00",
            "total_return": None,
            "total_return_pct": None,
            "day_change": None,
            "ceiling_price": None,
            "ceiling_gap_pct": None,
            "bazin_ceiling": None,
            "recurring_per_share": None,
            "months_held": None,
            "class_weight_pct": "100.00",
            "target_pct": None,
            "target_gap": None,
        }
    ]
    assert body["realized"][0]["profit"] == "192.00"
    assert body["realized"][0]["trade_date"] == "2026-01-15"


def test_preview_reports_line_errors_and_still_computes() -> None:
    content = "\n".join(
        [HEADER, "10/01/2026;ITSA4;compra;100;10;0", "xx;ITSA4;compra;1;1;0"]
    ).encode()

    body = upload(make_client(), content).json()  # type: ignore[attr-defined]

    assert len(body["positions"]) == 1
    assert body["errors"] == [{"line": 3, "message": body["errors"][0]["message"]}]


def test_day_trade_is_shown_apart_from_the_position() -> None:
    content = "\n".join(
        [HEADER, "10/01/2026;ITSA4;compra;100;10;0", "10/01/2026;ITSA4;venda;100;11;0"]
    ).encode()

    response = upload(make_client(), content)

    assert response.status_code == 200  # type: ignore[attr-defined]
    body = response.json()  # type: ignore[attr-defined]
    assert body["positions"] == []
    assert [(s["day_trade"], s["profit"]) for s in body["realized"]] == [(True, "100.00")]


def test_sale_without_position_is_rejected_with_a_readable_message() -> None:
    content = "\n".join([HEADER, "10/01/2026;ITSA4;venda;1;10;0"]).encode()

    response = upload(make_client(), content)

    assert response.status_code == 422  # type: ignore[attr-defined]
    assert "ITSA4" in response.json()["detail"]  # type: ignore[attr-defined]


def test_rejects_files_above_the_size_limit() -> None:
    response = upload(make_client(), b"a" * (MAX_UPLOAD_BYTES + 1))

    assert response.status_code == 413  # type: ignore[attr-defined]


def test_rejects_unsupported_file_types() -> None:
    response = upload(make_client(), b"%PDF-1.7 ...", filename="nota.pdf")

    assert response.status_code == 415  # type: ignore[attr-defined]


def test_template_can_be_downloaded() -> None:
    response = make_client().get("/portfolio/template.csv")

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert response.text.splitlines()[0].startswith("data;ticker;operacao")


@pytest.mark.parametrize("env", [AppEnv.STAGING, AppEnv.PROD])
@pytest.mark.parametrize(
    ("method", "path"), [("post", "/portfolio/preview"), ("get", "/portfolio/template.csv")]
)
def test_preview_is_disabled_outside_local_until_auth_exists(
    env: AppEnv, method: str, path: str
) -> None:
    response = getattr(make_client(env), method)(path)

    assert response.status_code == 404


def test_preview_accepts_the_b3_excel_export() -> None:
    import io  # noqa: PLC0415

    from openpyxl import Workbook  # noqa: PLC0415

    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    sheet.append(
        [
            "Data do Negócio",
            "Tipo de Movimentação",
            "Mercado",
            "Prazo/Vencimento",
            "Instituição",
            "Código de Negociação",
            "Quantidade",
            "Preço",
            "Valor",
        ]
    )
    sheet.append(["10/01/2026", "Compra", "Mercado à Vista", "-", "X", "BBAS3", 10, 25.5, 255.0])
    buffer = io.BytesIO()
    workbook.save(buffer)

    body = upload(make_client(), buffer.getvalue(), filename="negociacao.xlsx").json()  # type: ignore[attr-defined]

    assert body["source"] == "b3_negociacao"
    assert body["positions"][0]["total_cost"] == "255.00"


def test_preview_summarizes_totals_per_currency() -> None:
    content = "\n".join(
        [
            "data;ticker;operacao;quantidade;preco;custos;moeda",
            "10/01/2026;ITSA4;compra;100;10;0;BRL",
            "11/01/2026;BBAS3;compra;10;25;0;BRL",
            "12/01/2026;ITSA4;venda;50;12;0;BRL",
            "13/01/2026;VOO;compra;1;500;0;USD",
        ]
    ).encode()

    body = upload(make_client(), content).json()  # type: ignore[attr-defined]

    no_quotes = {
        "market_value": None,
        "unrealized_profit": None,
        "income_received": "0.00",
        "total_return": None,
        "total_return_pct": None,
    }
    assert body["summary"] == [
        {
            "currency": "BRL",
            "total_cost": "750.00",
            "realized_profit": "100.00",
            **no_quotes,
            "positions_without_quote": 2,
            "current_value": "750.00",
            "holdings_value": "0.00",
            "net_worth": "750.00",
        },
        {
            "currency": "USD",
            "total_cost": "500.00",
            "realized_profit": "0.00",
            **no_quotes,
            "positions_without_quote": 1,
            "current_value": "500.00",
            "holdings_value": "0.00",
            "net_worth": "500.00",
        },
    ]


def test_arithmetic_errors_become_422(monkeypatch: pytest.MonkeyPatch) -> None:
    from carteira.api.routes import portfolio  # noqa: PLC0415

    def explode(filename: str, content: bytes) -> None:
        raise ArithmeticError

    monkeypatch.setattr(portfolio, "preview_portfolio", explode)

    response = upload(make_client(), b"data;ticker\n")

    assert response.status_code == 422  # type: ignore[attr-defined]


def test_oversized_upload_is_rejected_by_the_middleware_before_parsing() -> None:
    response = upload(make_client(), b"a" * (MAX_UPLOAD_BYTES + 200 * 1024))

    assert response.status_code == 413  # type: ignore[attr-defined]
    assert "limite" in response.json()["detail"]  # type: ignore[attr-defined]


class FakeQuotes:
    def __init__(self) -> None:
        self.requested: dict[str, object] = {}

    def get_quotes(self, tickers: dict[str, object]) -> dict[str, object]:
        from datetime import UTC, datetime  # noqa: PLC0415
        from decimal import Decimal  # noqa: PLC0415

        from carteira.domain.market import Quote  # noqa: PLC0415
        from carteira.domain.money import Currency, Money  # noqa: PLC0415

        self.requested = dict(tickers)
        return {
            "ITSA4": Quote(
                ticker="ITSA4",
                price=Money(Decimal("12.00"), Currency.BRL),
                day_change_pct=Decimal("0.5"),
                as_of=datetime(2026, 11, 13, 18, tzinfo=UTC),
                name="Itaúsa",
            )
        }


def client_with_fake_quotes() -> tuple[TestClient, FakeQuotes]:
    from carteira.api.routes.portfolio import get_quote_provider  # noqa: PLC0415

    client = make_client()
    fake = FakeQuotes()
    client.app.dependency_overrides[get_quote_provider] = lambda: fake  # type: ignore[attr-defined]
    return client, fake


QUOTED_CSV = "\n".join(
    [HEADER, "10/01/2026;ITSA4;compra;100;10,00;0", "11/01/2026;XPTO3;compra;10;5,00;0"]
).encode()


def test_without_opt_in_no_quote_is_requested() -> None:
    client, fake = client_with_fake_quotes()

    body = upload(client, QUOTED_CSV).json()  # type: ignore[attr-defined]

    assert fake.requested == {}
    assert body["quotes_requested"] is False
    assert body["positions"][0]["market_value"] is None


def test_the_asset_name_comes_only_with_a_quote() -> None:
    client, _ = client_with_fake_quotes()

    quoted = client.post(
        "/portfolio/preview?quotes=true",
        files={"file": ("carteira.csv", QUOTED_CSV, "text/csv")},
        headers={"X-Carteira-Client": "web"},
    ).json()
    names = {p["ticker"]: p["name"] for p in quoted["positions"]}

    assert names == {"ITSA4": "Itaúsa", "XPTO3": None}
    plain = upload(client, QUOTED_CSV).json()  # type: ignore[attr-defined]
    assert [p["name"] for p in plain["positions"]] == [None, None]


def test_with_opt_in_positions_get_market_values() -> None:
    client, fake = client_with_fake_quotes()

    response = client.post(
        "/portfolio/preview?quotes=true",
        files={"file": ("c.csv", QUOTED_CSV, "text/csv")},
        headers={"x-carteira-client": "web"},
    )

    body = response.json()
    assert set(fake.requested) == {"ITSA4", "XPTO3"}
    assert body["quotes_requested"] is True
    itsa4, xpto3 = body["positions"]
    assert itsa4["market_price"] == "12.00"
    assert itsa4["market_value"] == "1200.00"
    assert itsa4["unrealized_profit"] == "200.00"
    assert itsa4["unrealized_pct"] == "20.00"
    assert itsa4["day_change_pct"] == "0.50"
    assert itsa4["quote_as_of"] == "2026-11-13T18:00:00Z"
    assert xpto3["market_value"] is None
    assert body["summary"][0]["market_value"] == "1200.00"
    assert body["summary"][0]["unrealized_profit"] == "200.00"
    assert body["summary"][0]["positions_without_quote"] == 1


def test_preview_requires_the_web_client_header_against_csrf() -> None:
    client = make_client()

    response = client.post(
        "/portfolio/preview",
        files={"file": ("c.csv", QUOTED_CSV, "text/csv")},
        headers={"x-carteira-client": ""},
    )

    assert response.status_code == 403


def test_cross_site_requests_are_rejected() -> None:
    client = make_client()

    response = client.post(
        "/portfolio/preview",
        files={"file": ("c.csv", QUOTED_CSV, "text/csv")},
        headers={"x-carteira-client": "web", "sec-fetch-site": "cross-site"},
    )

    assert response.status_code == 403


def test_errors_while_building_the_response_become_422(monkeypatch: pytest.MonkeyPatch) -> None:
    from carteira.api.routes import portfolio  # noqa: PLC0415

    def explode(*args: object, **kwargs: object) -> None:
        raise ArithmeticError

    monkeypatch.setattr(portfolio, "_build_response", explode)

    response = upload(make_client(), "\n".join([HEADER, "10/01/2026;ITSA4;compra;1;10;0"]).encode())

    assert response.status_code == 422  # type: ignore[attr-defined]


def test_allocation_weights_and_current_value_use_market_value_when_available() -> None:
    client, _ = client_with_fake_quotes()

    body = client.post(
        "/portfolio/preview?quotes=true",
        files={"file": ("c.csv", QUOTED_CSV, "text/csv")},
        headers={"x-carteira-client": "web"},
    ).json()

    # ITSA4 cotado: 1200,00; XPTO3 sem cotação: custo 50,00 → total estimado 1250,00
    assert body["summary"][0]["current_value"] == "1250.00"
    itsa4, xpto3 = body["positions"]
    assert itsa4["weight_pct"] == "96.00"
    assert xpto3["weight_pct"] == "4.00"


def test_without_quotes_weights_use_cost() -> None:
    body = upload(make_client(), QUOTED_CSV).json()  # type: ignore[attr-defined]

    assert body["summary"][0]["current_value"] == "1050.00"
    assert [p["weight_pct"] for p in body["positions"]] == ["95.24", "4.76"]
