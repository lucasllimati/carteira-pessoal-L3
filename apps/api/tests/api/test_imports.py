"""Importação persistida, idempotência e isolamento entre usuários (banco real)."""

import pytest
from fastapi.testclient import TestClient

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
HEADER = "data;ticker;operacao;quantidade;preco;custos"
FILE_1 = "\n".join(
    [HEADER, "10/01/2026;ITSA4;compra;100;10,00;0", "11/01/2026;ITSA4;compra;100;10,00;0"]
).encode()
FILE_2 = "\n".join(
    [
        HEADER,
        "10/01/2026;ITSA4;compra;100;10,00;0",
        "11/01/2026;ITSA4;compra;100;10,00;0",
        "12/01/2026;ITSA4;venda;50;12,00;0",
    ]
).encode()


def login_as(api: TestClient, email: str) -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def send(api: TestClient, content: bytes, name: str = "carteira.csv") -> dict[str, object]:
    response = api.post("/imports", files={"file": (name, content, "text/csv")}, headers=WEB)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def test_import_persists_and_portfolio_survives_new_requests(api: TestClient) -> None:
    login_as(api, "ana@example.com")

    result = send(api, FILE_1)

    assert result["inserted"] == 2
    assert result["duplicates"] == 0
    portfolio = api.get("/portfolio").json()
    assert portfolio["source"] == "ledger"
    assert portfolio["positions"][0]["quantity"] == "200"


def test_same_file_twice_is_a_no_op(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, FILE_1)

    again = send(api, FILE_1)

    assert again["already_imported"] is True
    assert again["inserted"] == 0
    assert api.get("/portfolio").json()["positions"][0]["quantity"] == "200"


def test_overlapping_file_only_adds_new_trades(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    send(api, FILE_1)

    result = send(api, FILE_2)

    assert result["inserted"] == 1
    assert result["duplicates"] == 2
    portfolio = api.get("/portfolio").json()
    assert portfolio["positions"][0]["quantity"] == "150"
    assert len(portfolio["realized"]) == 1


def test_import_that_breaks_the_ledger_is_rejected_atomically(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    oversell = "\n".join([HEADER, "10/01/2026;ITSA4;venda;1;10,00;0"]).encode()

    response = api.post("/imports", files={"file": ("c.csv", oversell, "text/csv")}, headers=WEB)

    assert response.status_code == 422
    assert api.get("/imports").json() == []
    assert api.get("/portfolio").json()["positions"] == []


def test_portfolio_adds_up_trading_costs_per_year_for_the_owner_only(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    trades = [
        "10/03/2025;ITSA4;compra;10;10,00;1,10",
        "11/08/2025;ITSA4;venda;5;12,00;2,20",
        "10/02/2026;ITSA4;compra;10;10,00;0,05",
    ]
    send(api, "\n".join([HEADER, *trades]).encode())

    assert api.get("/portfolio").json()["trading_costs"] == [
        {"year": 2026, "currency": "BRL", "amount": "0.05"},
        {"year": 2025, "currency": "BRL", "amount": "3.30"},
    ]

    login_as(api, "bia@example.com")
    assert api.get("/portfolio").json()["trading_costs"] == []


def test_users_never_see_each_others_data(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    import_id = send(api, FILE_1)["import_id"]

    login_as(api, "bia@example.com")

    assert api.get("/portfolio").json()["positions"] == []
    assert api.get("/imports").json() == []
    assert api.delete(f"/imports/{import_id}", headers=WEB).status_code == 404
    # o mesmo arquivo é importado de novo para a Bia, não marcado como já importado
    assert send(api, FILE_1)["already_imported"] is False


def test_deleting_an_import_removes_its_trades(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    first = send(api, FILE_1)["import_id"]
    second = send(api, FILE_2)["import_id"]

    assert api.delete(f"/imports/{second}", headers=WEB).status_code == 204

    imports = api.get("/imports").json()
    assert [item["id"] for item in imports] == [first]
    assert api.get("/portfolio").json()["realized"] == []


def test_deleting_an_import_that_others_depend_on_is_rejected(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    first = send(api, FILE_1)["import_id"]
    send(api, FILE_2)

    response = api.delete(f"/imports/{first}", headers=WEB)

    assert response.status_code == 409
    assert len(api.get("/imports").json()) == 2


@pytest.mark.parametrize(
    ("method", "path"),
    [("get", "/portfolio"), ("get", "/imports"), ("post", "/imports"), ("delete", "/imports/x")],
)
def test_ledger_routes_require_login(api: TestClient, method: str, path: str) -> None:
    response = getattr(api, method)(path, headers=WEB)

    assert response.status_code == 401


def test_import_rejects_oversized_unsupported_and_empty_files(api: TestClient) -> None:
    from carteira.api.routes.portfolio import MAX_UPLOAD_BYTES  # noqa: PLC0415

    login_as(api, "ana@example.com")

    def post(content: bytes, name: str) -> int:
        files = {"file": (name, content, "text/csv")}
        return api.post("/imports", files=files, headers=WEB).status_code

    assert post(b"a" * (MAX_UPLOAD_BYTES + 1), "c.csv") == 413
    assert post(b"%PDF-1.7", "nota.pdf") == 415
    assert post(HEADER.encode(), "vazio.csv") == 422


def test_import_arithmetic_errors_become_422(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from carteira.application import imports  # noqa: PLC0415

    login_as(api, "ana@example.com")

    def explode(*args: object, **kwargs: object) -> None:
        raise ArithmeticError

    monkeypatch.setattr(imports, "import_file", explode)

    response = api.post("/imports", files={"file": ("c.csv", FILE_1, "text/csv")}, headers=WEB)

    assert response.status_code == 422


def test_quotes_on_portfolio_require_the_web_client_header(api: TestClient) -> None:
    login_as(api, "ana@example.com")

    assert api.get("/portfolio?quotes=true").status_code == 403
    assert api.get("/portfolio").status_code == 200


def test_large_history_is_inserted_in_batches(api: TestClient) -> None:
    from datetime import date, timedelta  # noqa: PLC0415

    login_as(api, "ana@example.com")
    start = date(2000, 1, 3)
    lines = [HEADER] + [
        f"{(start + timedelta(days=i)).strftime('%d/%m/%Y')};ITSA4;compra;1;10,00;0"
        for i in range(6500)
    ]

    result = send(api, "\n".join(lines).encode())

    assert result["inserted"] == 6500


def test_values_beyond_column_limits_are_rejected_with_422(api: TestClient) -> None:
    login_as(api, "ana@example.com")
    content = "\n".join([HEADER, "10/01/2026;ITSA4;compra;1;9999999999999;0"]).encode()

    response = api.post("/imports", files={"file": ("c.csv", content, "text/csv")}, headers=WEB)

    assert response.status_code == 422
