"""Importação de vários arquivos de uma vez (Finanças): conta pelo número, repetidos,
um arquivo recusado não impede os outros, tetos e isolamento. Dados sintéticos."""

import pytest
from fastapi.testclient import TestClient
from httpx import Response

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def account(api: TestClient, name: str) -> str:
    body = {"name": name, "institution": "inter", "opening_date": "2026-11-01"}
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def ofx(number: str, *rows: tuple[str, str]) -> bytes:
    """Extrato fictício: (FITID, valor) por linha."""
    body = "".join(
        f"<STMTTRN><DTPOSTED>20261103<TRNAMT>{amount}<FITID>{fitid}<MEMO>Compra</STMTTRN>"
        for fitid, amount in rows
    )
    head = f"<OFX><STMTRS><CURDEF>BRL<BANKACCTFROM><ACCTID>{number}</BANKACCTFROM>"
    return f"{head}<BANKTRANLIST>{body}</BANKTRANLIST></STMTRS></OFX>".encode()


def send(
    api: TestClient,
    default: str,
    contents: list[bytes],
    *,
    preview: bool = False,
    accounts: str = "",
) -> Response:
    files = [
        ("files", (f"f{i}.ofx", c, "application/octet-stream")) for i, c in enumerate(contents)
    ]
    url = "/finance/imports/batch/preview" if preview else "/finance/imports/batch"
    data = {"account_id": default, "accounts": accounts}
    return api.post(url, data=data, files=files, headers=WEB)


def test_each_file_goes_to_the_account_of_its_number(api: TestClient) -> None:
    sign_up(api)
    first, second = account(api, "Primeira"), account(api, "Segunda")
    send(api, second, [ofx("22222-2", ("A1", "-1.00"))])

    done = send(api, first, [ofx("11111-1", ("B1", "-2.00")), ofx("22222-2", ("A2", "-3.00"))])

    assert done.status_code == 201, done.text
    body = done.json()
    assert [item["account_id"] for item in body] == [first, second]
    assert [item["result"]["inserted"] for item in body] == [1, 1]


def test_the_preview_counts_what_an_earlier_file_already_brings(api: TestClient) -> None:
    sign_up(api)
    bank = account(api, "Primeira")
    one = ofx("11111-1", ("A1", "-1.00"))
    both = ofx("11111-1", ("A1", "-1.00"), ("A2", "-2.00"))

    found = send(api, bank, [one, both, one], preview=True).json()

    duplicates = [[row["duplicate"] for row in item["preview"]["rows"]] for item in found]
    assert duplicates == [[False], [True, False], [True]]
    assert found[2]["preview"]["already_imported"] is True


def test_a_refused_file_does_not_stop_the_others(api: TestClient) -> None:
    sign_up(api)
    bank = account(api, "Primeira")
    good = ofx("11111-1", ("A1", "-1.00"))
    other = ofx("99999-9", ("Z1", "-9.00"))  # outro número, na mesma conta

    preview = send(api, bank, [good, other, b"PK planilha quebrada"], preview=True).json()
    done = send(api, bank, [good, other, b"PK planilha quebrada"]).json()

    assert preview[1]["preview"]["account_mismatch"] is True
    assert preview[2]["error"]
    assert done[0]["result"]["inserted"] == 1
    assert done[1]["error"]
    assert done[2]["error"]


def test_the_batch_has_ceilings(api: TestClient) -> None:
    sign_up(api)
    bank = account(api, "Primeira")
    small = ofx("11111-1", ("A1", "-1.00"))
    big = small + b" " * (1024 * 1024 + 100 * 1024)

    assert send(api, bank, [small] * 21).status_code == 422
    assert send(api, bank, [big, big], preview=True).status_code == 413


def test_another_persons_account_is_not_found(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    ana = account(api, "Da Ana")
    sign_up(api, "bia@example.com")
    bia = account(api, "Da Bia")
    content = [ofx("11111-1", ("A1", "-1.00"))]

    for preview in (True, False):
        assert send(api, ana, content, preview=preview).status_code == 404
        chosen = send(api, bia, content, preview=preview, accounts=ana)
        assert chosen.status_code == 404
    assert api.get("/finance/imports", headers=WEB).json() == []


def test_a_new_spreadsheet_format_is_left_to_be_imported_alone(api: TestClient) -> None:
    sign_up(api)
    bank = account(api, "Primeira")

    found = send(api, bank, [b"Quando;Quanto;O que\n01/11/2026;-1,00;X\n"], preview=True).json()

    assert (found[0]["needs_mapping"], found[0]["preview"]) == (True, None)


def test_too_many_lines_refuse_the_whole_batch(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("carteira.application.finance.imports.MAX_BATCH_ROWS", 2)
    sign_up(api)
    bank = account(api, "Primeira")
    files = [ofx("11111-1", ("A1", "-1.00"), ("A2", "-2.00")), ofx("11111-1", ("A3", "-3.00"))]

    assert send(api, bank, files, preview=True).status_code == 422
    assert send(api, bank, files).status_code == 422
    assert api.get("/finance/imports", headers=WEB).json() == []


def test_a_refused_currency_file_does_not_spoil_the_next_preview(api: TestClient) -> None:
    sign_up(api)
    bank = account(api, "Primeira")
    dollars = ofx("99999-9", ("A1", "-1.00")).replace(b"<CURDEF>BRL", b"<CURDEF>USD")

    found = send(api, bank, [dollars, ofx("11111-1", ("A1", "-1.00"))], preview=True).json()

    assert found[1]["preview"]["account_mismatch"] is False
    assert [row["duplicate"] for row in found[1]["preview"]["rows"]] == [False]
    assert "keys" not in found[1]["preview"]
    assert "number_mac" not in found[1]["preview"]


def test_one_heavy_batch_per_person_at_a_time(api: TestClient) -> None:
    from carteira.api.report_gate import ReportBusyError, get_finance_gate  # noqa: PLC0415

    class Busy:
        def slot(self, _user: object) -> object:
            raise ReportBusyError(per_user=True)

    sign_up(api)
    bank = account(api, "Primeira")
    api.app.dependency_overrides[get_finance_gate] = Busy  # type: ignore[attr-defined]
    try:
        for preview in (True, False):
            response = send(api, bank, [ofx("11111-1", ("A1", "-1.00"))], preview=preview)
            assert response.status_code == 429
    finally:
        api.app.dependency_overrides.pop(get_finance_gate, None)  # type: ignore[attr-defined]


def test_money_moved_between_my_accounts_is_flagged_in_the_preview(api: TestClient) -> None:
    sign_up(api)
    first, second = account(api, "Primeira"), account(api, "Segunda")
    files = [
        ofx("11111-1", ("A1", "-500.00"), ("A2", "-7.00")),
        ofx("22222-2", ("B1", "500.00")),
    ]

    found = send(api, first, files, preview=True, accounts=f"{first},{second}").json()

    flags = [[row["transfer"] for row in item["preview"]["rows"]] for item in found]
    assert flags == [[True, False], [True]]
