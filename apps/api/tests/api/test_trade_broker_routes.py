"""Corretora de cada lançamento: digitada, vinda do arquivo, em lote e isolada por pessoa."""

import io
import uuid

import pytest
from fastapi.testclient import TestClient
from openpyxl import Workbook

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
BUY: dict[str, object] = {
    "trade_date": "2026-01-12",
    "ticker": "ITSA4",
    "side": "buy",
    "quantity": "100",
    "unit_price": "10.25",
}
XP = "XP INVESTIMENTOS CCTVM S/A"
STATEMENT_HEADER = [
    "Entrada/Saída",
    "Data",
    "Movimentação",
    "Produto",
    "Instituição",
    "Quantidade",
    "Preço unitário",
    "Valor da Operação",
]
TRADING_HEADER = [
    "Data do Negócio",
    "Tipo de Movimentação",
    "Mercado",
    "Instituição",
    "Código de Negociação",
    "Quantidade",
    "Preço",
]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    body = {"email": email, "password": PASSWORD}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201


def create(api: TestClient, **changes: object) -> str:
    response = api.post("/trades", json={**BUY, **changes}, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def trades(api: TestClient) -> dict[str, dict[str, object]]:
    return {item["id"]: item for item in api.get("/trades").json()}


def xlsx(*rows: list[object]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    assert sheet is not None
    for row in rows:
        sheet.append(row)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def statement(broker: str | None, *, day: str = "12/01/2026") -> bytes:
    label = "Transferência - Liquidação"
    row = ["Credito", day, label, "ITSA4 - ITAUSA", broker, 100, 10.25, 1025]
    return xlsx(STATEMENT_HEADER, row)


def trading(broker: str) -> bytes:
    row = ["08/01/2026", "Compra", "Mercado à Vista", broker, "ITSA4", 100, 10.25]
    return xlsx(TRADING_HEADER, row)


def send(api: TestClient, content: bytes, name: str = "b3.xlsx") -> dict[str, object]:
    response = api.post("/imports", files={"file": (name, content)}, headers=WEB)
    assert response.status_code in {200, 201}, response.text
    return response.json()  # type: ignore[no-any-return]


def test_the_typed_broker_is_cleaned_and_shown(api: TestClient) -> None:
    sign_up(api)

    first = create(api, institution="  xp ")
    second = create(api, institution="Corretora   da Ana")
    none = create(api)

    saved = trades(api)
    assert [saved[key]["institution"] for key in (first, second, none)] == [
        "XP",
        "Corretora da Ana",
        None,
    ]
    history = api.get("/portfolio/assets/ITSA4/history").json()
    assert [row["institution"] for row in history] == ["XP", "Corretora da Ana", None]
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "trades"
    ]
    assert {row["institution"] for row in exported} == {"XP", "Corretora da Ana", None}


@pytest.mark.parametrize(
    "text", ["XP conta 12345-6", "Rico 123.456.789-00", "XP 1234567", "Rico ag 0001", "X" * 81]
)
def test_an_account_number_or_a_long_text_is_refused(api: TestClient, text: str) -> None:
    sign_up(api)

    response = api.post("/trades", json={**BUY, "institution": text}, headers=WEB)

    assert response.status_code == 422
    assert trades(api) == {}


def test_editing_without_the_field_keeps_the_broker(api: TestClient) -> None:
    """Os atalhos que só corrigem preço ou data não falam da corretora: ela fica."""
    sign_up(api)
    trade_id = create(api, institution="Rico")

    assert api.put(f"/trades/{trade_id}", json={**BUY, "quantity": "50"}, headers=WEB).is_success
    assert trades(api)[trade_id]["institution"] == "Rico"

    cleared = {**BUY, "institution": None}
    assert api.put(f"/trades/{trade_id}", json=cleared, headers=WEB).is_success
    assert trades(api)[trade_id]["institution"] is None


def test_the_broker_does_not_make_another_trade(api: TestClient) -> None:
    """Não entra na chave: o mesmo negócio do arquivo segue reconhecido."""
    sign_up(api)
    created = create(api, trade_date="2026-01-12", institution="Rico")

    result = send(api, statement(XP))

    assert (result["inserted"], result["duplicates"]) == (0, 1)
    assert trades(api)[created]["institution"] == "Rico"  # a da pessoa vale mais


def test_sending_an_old_file_again_fills_the_missing_broker(api: TestClient) -> None:
    sign_up(api)
    content = statement(XP)  # o mesmo arquivo, byte a byte
    first = send(api, content)
    [trade_id] = trades(api)
    assert trades(api)[trade_id]["institution"] == "XP"
    assert "corretora do arquivo" not in str(first["notes"])
    body = {"trade_ids": [trade_id], "institution": None}
    assert api.put("/trades/institution", json=body, headers=WEB).json() == {"updated": 1}

    again = send(api, content)

    assert again["already_imported"]
    assert again["notes"] == [
        "A corretora do arquivo entrou em 1 lançamento que já estava salvo sem ela."
    ]
    assert trades(api)[trade_id]["institution"] == "XP"
    actions = [item["action"] for item in api.get("/account/activity", headers=WEB).json()]
    assert "import.brokers_added" in actions


def test_the_other_file_of_the_same_trade_brings_the_broker(api: TestClient) -> None:
    """O extrato veio sem a corretora; o Excel de Negociação do mesmo negócio a completa."""
    sign_up(api)
    send(api, statement(None))
    [trade_id] = trades(api)
    assert trades(api)[trade_id]["institution"] is None

    result = send(api, trading("RICO INVESTIMENTOS - GRUPO XP"))

    assert result["inserted"] == 0
    assert "A corretora do arquivo entrou em 1 lançamento" in str(result["notes"])
    assert trades(api)[trade_id]["institution"] == "Rico"


def test_the_same_broker_in_many_trades_at_once(api: TestClient) -> None:
    sign_up(api)
    ids = [create(api, quantity=str(n)) for n in (1, 2, 3)]

    body = {"trade_ids": ids[:2], "institution": "avenue"}
    response = api.put("/trades/institution", json=body, headers=WEB)

    assert response.json() == {"updated": 2}
    saved = trades(api)
    assert [saved[key]["institution"] for key in ids] == ["Avenue", "Avenue", None]
    assert saved[ids[0]]["edited_at"] is None  # não é correção do negócio


def test_the_portfolio_says_how_much_is_in_each_broker(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    create(api, quantity="60", institution="XP")
    create(api, quantity="30", institution="Inter")
    create(api, quantity="10")

    [position] = api.get("/portfolio", headers=WEB).json()["positions"]

    assert position["brokers"] == ["Inter", "XP"]
    assert position["broker_split"] == [
        {"broker": "XP", "pct": "60.0000"},
        {"broker": "Inter", "pct": "30.0000"},
        {"broker": None, "pct": "10.0000"},
    ]
    sign_up(api, "bia@example.com")
    assert api.get("/portfolio", headers=WEB).json()["positions"] == []


def test_a_trade_of_another_person_undoes_the_whole_batch(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    theirs = create(api, institution="XP")
    sign_up(api, "bia@example.com")
    mine = create(api)

    for foreign in (theirs, str(uuid.uuid4())):
        body = {"trade_ids": [mine, foreign], "institution": "Inter"}
        assert api.put("/trades/institution", json=body, headers=WEB).status_code == 404
    assert trades(api)[mine]["institution"] is None

    api.cookies.clear()
    login = {"email": "ana@example.com", "password": PASSWORD}
    assert api.post("/auth/login", json=login, headers=WEB).status_code == 200
    assert trades(api)[theirs]["institution"] == "XP"


def test_the_batch_needs_login_the_web_header_and_a_list(api: TestClient) -> None:
    body: dict[str, object] = {"trade_ids": [str(uuid.uuid4())], "institution": "XP"}
    assert api.put("/trades/institution", json=body, headers=WEB).status_code == 401
    sign_up(api)
    assert api.put("/trades/institution", json=body).status_code == 403
    empty = {"trade_ids": [], "institution": "XP"}
    assert api.put("/trades/institution", json=empty, headers=WEB).status_code == 422
    mine = create(api)
    account = {"trade_ids": [mine], "institution": "XP 1234567"}
    assert api.put("/trades/institution", json=account, headers=WEB).status_code == 422
    too_many = {"trade_ids": [str(uuid.uuid4()) for _ in range(5_001)], "institution": "XP"}
    assert api.put("/trades/institution", json=too_many, headers=WEB).status_code == 422
    twice = {"trade_ids": [mine, mine], "institution": "XP"}
    assert api.put("/trades/institution", json=twice, headers=WEB).json() == {"updated": 1}


def test_the_batch_stays_in_the_portfolio_in_use(api: TestClient) -> None:
    sign_up(api)
    mine = create(api)
    created = api.post("/portfolios", json={"name": "Carteira 2"}, headers=WEB).json()["id"]
    second = {**WEB, "x-carteira-portfolio": str(created)}

    body = {"trade_ids": [mine], "institution": "XP"}
    assert api.put("/trades/institution", json=body, headers=second).status_code == 404
    assert trades(api)[mine]["institution"] is None


def test_the_same_file_of_another_person_or_portfolio_fills_nothing_here(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    content = statement(XP)
    send(api, content)
    [mine] = trades(api)
    clear = {"trade_ids": [mine], "institution": None}
    assert api.put("/trades/institution", json=clear, headers=WEB).is_success
    created = api.post("/portfolios", json={"name": "Carteira 2"}, headers=WEB).json()["id"]
    second = {**WEB, "x-carteira-portfolio": str(created)}

    file = {"file": ("b3.xlsx", content)}
    assert api.post("/imports", files=file, headers=second).status_code == 201
    sign_up(api, "bia@example.com")
    send(api, content)

    api.cookies.clear()
    login = {"email": "ana@example.com", "password": PASSWORD}
    assert api.post("/auth/login", json=login, headers=WEB).status_code == 200
    assert trades(api)[mine]["institution"] is None


def test_the_spreadsheet_keeps_the_broker(api: TestClient) -> None:
    """A planilha não tem a corretora: corrigir por ela não apaga a que está salva."""
    sign_up(api)
    trade_id = create(api, institution="Nomad")
    sheet = api.get("/trades/sheet?file_format=csv", headers=WEB).content.decode("utf-8-sig")
    changed = sheet.replace(";100;", ";90;").encode()
    assert changed != sheet.encode()
    files = {"file": ("carteira.csv", changed, "text/csv")}
    plan = api.post("/trades/sheet/preview", files=files, headers=WEB)
    assert plan.status_code == 200, plan.text

    applied = api.post(
        "/trades/sheet",
        files=files,
        data={"fingerprint": plan.json()["fingerprint"]},
        headers=WEB,
    )

    assert applied.status_code == 200, applied.text
    saved = trades(api)[trade_id]
    assert (saved["quantity"], saved["institution"]) == ("90", "Nomad")
