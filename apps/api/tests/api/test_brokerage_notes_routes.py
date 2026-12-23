"""Notas de corretagem em PDF: prévia, aplicar, desfazer, senha e isolamento (ADR 0017)."""

import json
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.models import (
    BrokerageNoteFeeRow,
    BrokerageNoteRow,
    ImportRow,
    TradeRow,
)
from carteira.adapters.persistence.repositories import LedgerRepository
from carteira.application import brokerage_notes as cases
from carteira.domain import brokerage

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
FIXTURES = Path(__file__).parents[1] / "fixtures" / "sinacor"
BUY = (FIXTURES / "nota-compra.txt").read_text(encoding="utf-8")
SELL = (FIXTURES / "nota-venda.txt").read_text(encoding="utf-8")
LOCKED = (FIXTURES / "nota-com-senha.pdf").read_bytes()
URL = "/imports/brokerage-notes"
MakePdf = Callable[..., bytes]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def trade(
    api: TestClient, day: str, ticker: str, quantity: str, price: str, *, side: str = "buy"
) -> str:
    body = {
        "trade_date": day,
        "ticker": ticker,
        "side": side,
        "quantity": quantity,
        "unit_price": price,
    }
    response = api.post("/trades", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def came_settled(factory: sessionmaker[Session], trade_id: str) -> None:
    """Como se o lançamento tivesse vindo do extrato de Movimentação (data de liquidação)."""
    with factory.begin() as session:
        session.execute(
            update(TradeRow)
            .where(TradeRow.id == uuid.UUID(trade_id))
            .values(is_settlement_date=True)
        )


def bought(api: TestClient, factory: sessionmaker[Session]) -> tuple[str, str]:
    """Os dois negócios da nota de compra: o FII pelo pregão e a ação pela liquidação."""
    fund = trade(api, "2026-03-10", "ABCD11", "10", "100.00")
    stock = trade(api, "2026-03-12", "WXYZ3", "5", "10.00")
    came_settled(factory, stock)
    return fund, stock


def upload(content: bytes) -> dict[str, tuple[str, bytes, str]]:
    return {"file": ("nota.pdf", content, "application/pdf")}


def preview(api: TestClient, content: bytes, password: str = "") -> dict[str, Any]:
    response = api.post(
        f"{URL}/preview", files=upload(content), data={"password": password}, headers=WEB
    )
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def matched(found: dict[str, Any]) -> list[dict[str, object]]:
    """As escolhas que a tela manda por padrão: cada linha casada."""
    return [
        {"note": note["key"], "line": index, "trade_id": line["trade_ids"][0]}
        for note in found["notes"]
        for index, line in enumerate(note["lines"])
        if line["status"] == "matched"
    ]


def send(api: TestClient, content: bytes, choices: list[dict[str, object]]) -> Any:
    data = {"assignments": json.dumps(choices)}
    return api.post(URL, files=upload(content), data=data, headers=WEB)


def apply(api: TestClient, content: bytes) -> dict[str, Any]:
    response = send(api, content, matched(preview(api, content)))
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def saved(api: TestClient) -> dict[str, tuple[str, str, bool]]:
    return {
        t["ticker"]: (t["trade_date"], t["fees"], t["is_settlement_date"])
        for t in api.get("/trades", headers=WEB).json()
    }


def notes(api: TestClient) -> list[dict[str, Any]]:
    return api.get(URL, headers=WEB).json()  # type: ignore[no-any-return]


def test_the_preview_matches_each_line_and_writes_nothing(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    fund, stock = bought(api, session_factory)

    found = preview(api, note_pdf([BUY]))

    [note] = found["notes"]
    assert (note["number"], note["costs"], note["applied"]) == ("1001", "5.24", False)
    assert [(line["status"], line["fee"], line["trade_ids"]) for line in note["lines"]] == [
        ("matched", "4.99", [fund]),
        ("matched", "0.25", [stock]),
    ]
    assert {t["id"] for t in found["trades"]} == {fund, stock}
    assert notes(api) == []
    assert saved(api)["ABCD11"] == ("2026-03-10", "0.00", False)


def test_applying_writes_the_fees_and_the_trade_date(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    bought(api, session_factory)

    done = apply(api, note_pdf([BUY]))

    assert done == {
        "notes": 1,
        "trades": 2,
        "redated": 1,
        "dates_kept": False,
        "created": 0,
        "adjusted": 0,
    }
    assert saved(api) == {
        "ABCD11": ("2026-03-10", "4.99", False),
        "WXYZ3": ("2026-03-10", "0.25", False),
    }
    [note] = notes(api)
    assert (note["number"], note["costs"], note["trades"]) == ("1001", "5.24", 2)


def test_applying_the_same_note_again_does_not_add_the_fees_twice(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    bought(api, session_factory)
    apply(api, note_pdf([BUY]))

    again = preview(api, note_pdf([BUY]))
    apply(api, note_pdf([BUY]))

    assert again["notes"][0]["applied"] is True
    assert len(notes(api)) == 1
    assert saved(api)["ABCD11"] == ("2026-03-10", "4.99", False)
    assert saved(api)["WXYZ3"] == ("2026-03-10", "0.25", False)


def test_reading_an_applied_note_again_brings_the_choice_made_before(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    _, stock = bought(api, session_factory)
    trade(api, "2026-03-10", "WXYZ3", "5", "10.00")  # igual à ação: a linha fica ambígua
    first = preview(api, note_pdf([BUY]))
    key = first["notes"][0]["key"]
    chosen = [*matched(first), {"note": key, "line": 1, "trade_id": stock}]
    assert send(api, note_pdf([BUY]), chosen).status_code == 201

    [note] = preview(api, note_pdf([BUY]))["notes"]

    line = note["lines"][1]
    assert (line["status"], line["previous_trade_id"]) == ("ambiguous", stock)
    assert note["lines"][0]["previous_trade_id"] is None
    assert first["notes"][0]["lines"][1]["previous_trade_id"] is None


def test_undoing_brings_back_the_previous_fees_and_date(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    bought(api, session_factory)
    apply(api, note_pdf([BUY]))

    response = api.delete(f"{URL}/{notes(api)[0]['id']}", headers=WEB)

    assert response.json() == {"restored": 2, "kept": 0, "dates_kept": False, "removed": 0}
    assert saved(api) == {
        "ABCD11": ("2026-03-10", "0.00", False),
        "WXYZ3": ("2026-03-12", "0.00", True),
    }
    assert notes(api) == []


def test_undoing_keeps_a_fee_the_person_changed_later(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    # Linha de arquivo: corrigida no lugar (o lançamento manual é recriado ao editar).
    csv = b"data;ticker;operacao;quantidade;preco;custos\n10/03/2026;ABCD11;compra;10;100,00;0"
    files = {"file": ("neg.csv", csv, "text/csv")}
    assert api.post("/imports", files=files, headers=WEB).status_code == 201
    [fund] = [t["id"] for t in api.get("/trades", headers=WEB).json()]
    stock = trade(api, "2026-03-12", "WXYZ3", "5", "10.00")
    came_settled(session_factory, stock)
    apply(api, note_pdf([BUY]))
    changed = {
        "trade_date": "2026-03-10",
        "ticker": "ABCD11",
        "side": "buy",
        "quantity": "10",
        "unit_price": "100.00",
        "fees": "9.00",
    }
    assert api.put(f"/trades/{fund}", json=changed, headers=WEB).status_code == 200

    response = api.delete(f"{URL}/{notes(api)[0]['id']}", headers=WEB)

    assert response.json()["kept"] == 1
    assert saved(api)["ABCD11"][1] == "9.00"


def test_another_source_with_the_trade_date_does_not_erase_the_note_fees(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    _, stock = bought(api, session_factory)
    apply(api, note_pdf([BUY]))

    with session_factory.begin() as session:
        row = session.scalars(select(TradeRow).where(TradeRow.id == uuid.UUID(stock))).one()
        repo = LedgerRepository(session, row.portfolio_id)
        repo.retime_trade(row.user_id, row.id, row.trade_date, row.fees * 0)

    assert saved(api)["WXYZ3"][1] == "0.25"


def test_undoing_after_another_source_confirmed_the_trade_date_keeps_it(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    _, stock = bought(api, session_factory)
    apply(api, note_pdf([BUY]))
    with session_factory.begin() as session:  # o Excel de Negociação traz o pregão, sem custos
        row = session.scalars(select(TradeRow).where(TradeRow.id == uuid.UUID(stock))).one()
        repo = LedgerRepository(session, row.portfolio_id)
        repo.retime_trade(row.user_id, row.id, row.trade_date, row.fees * 0)

    api.delete(f"{URL}/{notes(api)[0]['id']}", headers=WEB)

    assert saved(api)["WXYZ3"] == ("2026-03-10", "0.00", False)


def test_a_sale_keeps_the_settlement_date_when_the_trade_date_would_break_the_history(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    trade(api, "2026-03-11", "WXYZ4", "100", "4.00")  # compra depois do pregão da venda
    sale = trade(api, "2026-03-12", "WXYZ4", "100", "5.50", side="sell")
    came_settled(session_factory, sale)

    done = apply(api, note_pdf([SELL]))

    assert done == {
        "notes": 1,
        "trades": 1,
        "redated": 0,
        "dates_kept": True,
        "created": 0,
        "adjusted": 0,
    }
    sold = [t for t in api.get("/trades", headers=WEB).json() if t["side"] == "sell"]
    assert [(t["trade_date"], t["fees"]) for t in sold] == [("2026-03-12", "0.18")]


def test_choices_the_match_did_not_offer_are_refused(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    fund, _ = bought(api, session_factory)
    other = trade(api, "2026-01-05", "WXYZ3", "1", "9.00")
    content = note_pdf([BUY])
    first, second = matched(preview(api, content))

    stranger = send(api, content, [{**first, "trade_id": other}])
    swapped = send(api, content, [first, {**second, "trade_id": fund}])
    nothing = send(api, content, [])

    assert [r.status_code for r in (stranger, swapped, nothing)] == [422, 422, 422]
    assert notes(api) == []


def test_a_locked_pdf_asks_for_the_password(api: TestClient) -> None:
    sign_up(api)
    url = f"{URL}/preview"

    missing = api.post(url, files=upload(LOCKED), headers=WEB)
    wrong = api.post(url, files=upload(LOCKED), data={"password": "999"}, headers=WEB)

    assert (missing.status_code, missing.json()["code"]) == (422, "password_required")
    assert (wrong.status_code, wrong.json()["code"]) == (422, "wrong_password")
    assert "999" not in wrong.text
    assert preview(api, LOCKED, "123")["notes"][0]["number"] == "1001"


def test_files_that_are_not_notes_are_refused(api: TestClient, note_pdf: MakePdf) -> None:
    sign_up(api)
    url = f"{URL}/preview"
    big = b"%PDF-" + b"0" * (2 * 1024 * 1024)
    long_password = {"password": "9" * 500}

    text = api.post(url, files=upload(b"a;b"), headers=WEB)
    large = api.post(url, files=upload(big), headers=WEB)
    other = api.post(url, files=upload(note_pdf(["Recibo qualquer"])), headers=WEB)
    password = api.post(url, files=upload(LOCKED), data=long_password, headers=WEB)

    assert [r.status_code for r in (text, large, other, password)] == [415, 413, 422, 422]
    assert "9999" not in password.text


def test_another_person_and_another_portfolio_cannot_reach_my_note(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api, "ana@example.com")
    fund, _ = bought(api, session_factory)
    content = note_pdf([BUY])
    choices = matched(preview(api, content))
    apply(api, content)
    mine = f"{URL}/{notes(api)[0]['id']}"
    second = api.post("/portfolios", json={"name": "Outra"}, headers=WEB).json()["id"]
    elsewhere = {**WEB, "X-Carteira-Portfolio": second}

    assert api.get(URL, headers=elsewhere).json() == []
    assert api.delete(mine, headers=elsewhere).status_code == 404

    sign_up(api, "bia@example.com")

    assert notes(api) == []
    assert api.delete(mine, headers=WEB).status_code == 404
    assert api.delete(f"{URL}/nada", headers=WEB).status_code == 404
    lines = preview(api, content)["notes"][0]["lines"]
    assert [line["status"] for line in lines] == ["missing", "missing"]
    # Na conta de outra pessoa, nada nos dias: o motivo não revela os lançamentos alheios.
    assert [line["reason"] for line in lines] == ["no_trades", "no_trades"]
    assert send(api, content, choices).status_code == 422
    assert send(api, content, [{**choices[0], "trade_id": fund}]).status_code == 422


def test_removing_the_trades_leaves_the_note_free_to_apply_again(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    fund, stock = bought(api, session_factory)
    apply(api, note_pdf([BUY]))
    for trade_id in (fund, stock):
        assert api.delete(f"/trades/{trade_id}", headers=WEB).status_code == 204
    bought(api, session_factory)

    apply(api, note_pdf([BUY]))

    assert [note["trades"] for note in notes(api)] == [2]


def test_the_export_carries_the_notes(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    bought(api, session_factory)
    apply(api, note_pdf([BUY]))

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    [note] = body["brokerage_notes"]
    assert (note["number"], note["costs"], len(note["file_sha256"])) == ("1001", "5.24", 64)
    assert sorted(t["applied_fees"] for t in note["trades"]) == ["0.25", "4.99"]
    assert sorted(t["previous_is_settlement"] for t in note["trades"]) == [False, True]


def test_deleting_the_account_removes_the_notes(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    bought(api, session_factory)
    apply(api, note_pdf([BUY]))
    body = {"password": PASSWORD, "confirmation": "APAGAR"}

    assert api.post("/account/delete", json=body, headers=WEB).status_code == 204

    with session_factory() as session:
        left = [
            session.scalar(select(func.count()).select_from(table))
            for table in (BrokerageNoteRow, BrokerageNoteFeeRow)
        ]
    assert left == [0, 0]


def test_numbers_in_the_file_name_are_hidden(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    bought(api, session_factory)
    content = note_pdf([BUY])
    data = {"assignments": json.dumps(matched(preview(api, content)))}
    files = {"file": ("nota 123.456.789-00 conta 7654321.pdf", content, "application/pdf")}

    assert api.post(URL, files=files, data=data, headers=WEB).status_code == 201

    [note] = notes(api)
    assert note["file_name"] == "nota **** conta ****.pdf"
    assert (
        "7654321" not in api.post("/account/export", json={"password": PASSWORD}, headers=WEB).text
    )


def test_editing_a_manual_trade_keeps_the_note_able_to_take_its_fee_back(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    fund, _ = bought(api, session_factory)
    apply(api, note_pdf([BUY]))
    changed = {
        "trade_date": "2026-03-10",
        "ticker": "ABCD11",
        "side": "buy",
        "quantity": "11",
        "unit_price": "100.00",
        "fees": "4.99",
    }
    assert api.put(f"/trades/{fund}", json=changed, headers=WEB).status_code == 200

    response = api.delete(f"{URL}/{notes(api)[0]['id']}", headers=WEB)

    assert response.json()["restored"] == 2
    assert saved(api)["ABCD11"][1] == "0.00"


def test_applying_one_note_of_a_file_reserves_the_trades_as_the_preview_did(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    _, stock = bought(api, session_factory)
    content = note_pdf([BUY, BUY.replace("1001 1 10/03/2026", "1002 1 10/03/2026")])
    first, second = preview(api, content)["notes"]
    assert [line["status"] for line in second["lines"]] == ["missing", "missing"]
    assert [line["reason"] for line in second["lines"]] == ["taken", "taken"]
    assert all(line["reason"] is None for line in first["lines"])

    forged = send(api, content, [{"note": second["key"], "line": 1, "trade_id": stock}])

    assert forged.status_code == 422
    assert notes(api) == []
    assert (
        send(api, content, [{"note": first["key"], "line": 1, "trade_id": stock}]).status_code
        == 201
    )


def test_a_day_with_too_many_equal_trades_is_refused_with_the_reason(
    api: TestClient,
    session_factory: sessionmaker[Session],
    note_pdf: MakePdf,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sign_up(api)
    bought(api, session_factory)
    trade(api, "2026-03-10", "XPTO3", "5", "10.00")
    monkeypatch.setattr(brokerage, "MAX_SAME", 1)

    response = api.post(f"{URL}/preview", files=upload(note_pdf([BUY])), headers=WEB)

    assert response.status_code == 422
    assert "iguais demais" in response.json()["detail"]


@pytest.mark.parametrize("path", [f"{URL}/preview", URL])
def test_sending_needs_the_web_client_header(api: TestClient, path: str) -> None:
    sign_up(api)

    assert api.post(path, files=upload(LOCKED), data={"assignments": "[]"}).status_code == 403


# Vários PDFs de uma vez.

EARLIER_BUY = BUY.replace("1001 1 10/03/2026", "1003 1 03/03/2026").replace(
    "12/03/2026", "05/03/2026"
)


def uploads(*contents: bytes) -> list[tuple[str, tuple[str, bytes, str]]]:
    return [
        ("file", (f"nota-{index}.pdf", content, "application/pdf"))
        for index, content in enumerate(contents, start=1)
    ]


def preview_all(api: TestClient, *contents: bytes, password: str = "") -> dict[str, Any]:
    response = api.post(
        f"{URL}/preview", files=uploads(*contents), data={"password": password}, headers=WEB
    )
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def apply_all(api: TestClient, *contents: bytes) -> dict[str, Any]:
    choices = matched(preview_all(api, *contents))
    data = {"assignments": json.dumps(choices)}
    response = api.post(URL, files=uploads(*contents), data=data, headers=WEB)
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def test_several_files_are_read_and_applied_together(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    bought(api, session_factory)
    trade(api, "2026-01-05", "WXYZ4", "100", "4.00")
    trade(api, "2026-03-10", "WXYZ4", "100", "5.50", side="sell")
    first, second = note_pdf([BUY]), note_pdf([SELL])

    found = preview_all(api, first, second)
    done = apply_all(api, first, second)

    assert [(n["number"], n["file"]) for n in found["notes"]] == [("1001", 0), ("1002", 1)]
    assert found["files"] == [{"notes": 1, "error": None, "code": None}] * 2
    assert (done["notes"], done["trades"]) == (2, 3)
    assert {(n["number"], n["file_name"]) for n in notes(api)} == {
        ("1001", "nota-1.pdf"),
        ("1002", "nota-2.pdf"),
    }


def test_a_file_that_cannot_be_read_does_not_stop_the_others(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    bought(api, session_factory)

    found = preview_all(api, b"a;b", note_pdf([BUY]), LOCKED)

    assert [(f["notes"], f["code"]) for f in found["files"]] == [
        (0, None),
        (1, None),
        (0, "password_required"),
    ]
    assert "não é um PDF" in found["files"][0]["error"]
    assert [(n["number"], n["file"]) for n in found["notes"]] == [("1001", 1)]


def test_the_same_note_in_two_files_is_read_once(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    bought(api, session_factory)

    found = preview_all(api, note_pdf([BUY]), note_pdf([BUY]))

    assert [(n["number"], n["file"]) for n in found["notes"]] == [("1001", 0)]
    [repeated] = found["errors"]
    assert (repeated["file"], "repetida" in repeated["message"]) == (1, True)


def test_two_files_never_get_the_same_trade(api: TestClient, note_pdf: MakePdf) -> None:
    sign_up(api)
    twin = SELL.replace("1002 1", "1004 1")
    trade(api, "2026-01-05", "WXYZ4", "100", "4.00")
    sale = trade(api, "2026-03-10", "WXYZ4", "100", "5.50", side="sell")

    found = preview_all(api, note_pdf([SELL]), note_pdf([twin]))

    lines = [n["lines"][0] for n in found["notes"]]
    assert [(line["status"], line["trade_ids"]) for line in lines] == [
        ("matched", [sale]),
        ("missing", []),
    ]


def test_one_day_that_cannot_move_does_not_hold_the_other_dates(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    trade(api, "2026-03-03", "ABCD11", "10", "100.00")
    stock = trade(api, "2026-03-05", "WXYZ3", "5", "10.00")
    came_settled(session_factory, stock)
    trade(api, "2026-03-11", "WXYZ4", "100", "4.00")  # compra depois do pregão da venda
    sale = trade(api, "2026-03-12", "WXYZ4", "100", "5.50", side="sell")
    came_settled(session_factory, sale)

    done = apply_all(api, note_pdf([SELL]), note_pdf([EARLIER_BUY]))

    assert done == {
        "notes": 2,
        "trades": 3,
        "redated": 1,
        "dates_kept": True,
        "created": 0,
        "adjusted": 0,
    }
    assert saved(api)["WXYZ3"][0] == "2026-03-03"
    [sold] = [t for t in api.get("/trades", headers=WEB).json() if t["side"] == "sell"]
    assert sold["trade_date"] == "2026-03-12"


def test_a_batch_has_a_limit_of_files_and_of_size_per_file(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    url = f"{URL}/preview"
    small = note_pdf(["Recibo qualquer"])
    big = b"%PDF-" + b"0" * (2 * 1024 * 1024)

    many = api.post(url, files=uploads(*[small] * 101), headers=WEB)
    large = api.post(url, files=uploads(small, big), headers=WEB)

    assert (many.status_code, large.status_code) == (422, 413)
    assert "100" in many.json()["detail"]
    assert "arquivo 2" in large.json()["detail"].lower()


def test_applying_a_batch_with_a_file_that_cannot_be_read_writes_nothing(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    bought(api, session_factory)
    good = note_pdf([BUY])
    choices = matched(preview(api, good))

    response = api.post(
        URL, files=uploads(good, b"a;b"), data={"assignments": json.dumps(choices)}, headers=WEB
    )

    assert response.status_code == 415
    assert response.json()["detail"].startswith("Arquivo 2:")
    assert notes(api) == []


def test_an_asset_that_cannot_move_does_not_hold_another_of_the_same_day(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    bought(api, session_factory)
    trade(api, "2026-03-11", "WXYZ4", "100", "4.00")  # compra depois do pregão da venda
    sale = trade(api, "2026-03-12", "WXYZ4", "100", "5.50", side="sell")
    came_settled(session_factory, sale)

    done = apply_all(api, note_pdf([BUY]), note_pdf([SELL]))

    assert (done["redated"], done["dates_kept"]) == (1, True)
    assert saved(api)["WXYZ3"][0] == "2026-03-10"


def test_applying_again_survives_a_sale_made_after_the_new_date(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    bought(api, session_factory)
    apply(api, note_pdf([BUY]))
    trade(api, "2026-03-11", "WXYZ3", "5", "11.00", side="sell")  # só cabe com o pregão
    trade(api, "2026-03-11", "WXYZ4", "100", "4.00")
    blocked = trade(api, "2026-03-12", "WXYZ4", "100", "5.50", side="sell")
    came_settled(session_factory, blocked)

    done = apply_all(api, note_pdf([BUY]), note_pdf([SELL]))

    assert (done["notes"], done["dates_kept"]) == (2, True)
    assert saved(api)["ABCD11"] == ("2026-03-10", "4.99", False)


def june(api: TestClient) -> dict[str, Any]:
    months = api.get("/tax/monthly", headers=WEB).json()["months"]
    return next(m for m in months if m["month"] == "2026-03")


def test_the_monthly_tax_uses_the_withholding_printed_on_the_note(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    trade(api, "2026-01-05", "WXYZ4", "100", "4.00")
    trade(api, "2026-03-10", "WXYZ4", "100", "5.50", side="sell")

    before = june(api)
    apply(api, note_pdf([SELL]))
    after = june(api)
    [exported] = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "brokerage_notes"
    ]
    assert [item["withheld"] for item in exported["trades"]] == ["0.02"]
    api.delete(f"{URL}/{notes(api)[0]['id']}", headers=WEB)
    undone = june(api)

    assert (before["withholding"], before["withholding_noted"]) == ("0.00", "0.00")
    assert (after["withholding"], after["withholding_noted"]) == ("0.02", "0.02")
    assert (undone["withholding"], undone["withholding_noted"]) == ("0.00", "0.00")


def test_editing_the_sale_keeps_the_withholding_of_the_note(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    trade(api, "2026-01-05", "WXYZ4", "100", "4.00")
    sale = trade(api, "2026-03-10", "WXYZ4", "100", "5.50", side="sell")
    apply(api, note_pdf([SELL]))
    body = {
        "trade_date": "2026-03-10",
        "ticker": "WXYZ4",
        "side": "sell",
        "quantity": "100",
        "unit_price": "5.50",
        "fees": "0.20",
    }

    assert api.put(f"/trades/{sale}", json=body, headers=WEB).status_code == 200

    assert june(api)["withholding_noted"] == "0.02"


def noted_by_month(api: TestClient) -> set[str]:
    months = api.get("/tax/monthly", headers=WEB).json()["months"]
    return {month["withholding_noted"] for month in months}


@pytest.mark.fiscal
@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("trade_date", "2026-04-10"),
        ("quantity", "90"),
        ("unit_price", "5.60"),
        ("ticker", "ZZZZ4"),
        ("side", "buy"),
    ],
)
@pytest.mark.parametrize("imported", [False, True], ids=["manual", "from-file"])
def test_changing_the_sale_itself_drops_the_withholding_of_the_note(
    api: TestClient, note_pdf: MakePdf, field: str, value: str, imported: bool
) -> None:
    """irrf-007: a parte no IRRF é daquela venda; se o negócio muda, volta a estimar."""
    sign_up(api)
    trade(api, "2026-01-06", "ZZZZ4", "100", "4.00")
    if imported:
        rows = [
            "data;ticker;operacao;quantidade;preco;custos",
            "05/01/2026;WXYZ4;compra;100;4,00;0",
            "10/03/2026;WXYZ4;venda;100;5,50;0",
        ]
        files = {"file": ("c.csv", chr(10).join(rows), "text/csv")}
        assert api.post("/imports", files=files, headers=WEB).status_code == 201
        [sale] = [t["id"] for t in api.get("/trades", headers=WEB).json() if t["side"] == "sell"]
    else:
        trade(api, "2026-01-05", "WXYZ4", "100", "4.00")
        sale = trade(api, "2026-03-10", "WXYZ4", "100", "5.50", side="sell")
    apply(api, note_pdf([SELL]))
    assert june(api)["withholding_noted"] == "0.02"
    body = {
        "trade_date": "2026-03-10",
        "ticker": "WXYZ4",
        "side": "sell",
        "quantity": "100",
        "unit_price": "5.50",
        "fees": "0.18",
    }

    response = api.put(f"/trades/{sale}", json={**body, field: value}, headers=WEB)

    assert response.status_code == 200, response.text
    assert noted_by_month(api) <= {"0.00"}
    [exported] = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "brokerage_notes"
    ]
    assert [item["withheld"] for item in exported["trades"]] == [None]


@pytest.mark.fiscal
def test_lines_the_exchange_joined_add_up_their_withholding(
    api: TestClient, note_pdf: MakePdf
) -> None:
    """irrf-006: duas linhas da nota que a B3 juntou num lançamento levam a soma das partes."""
    sign_up(api)
    trade(api, "2026-01-05", "WXYZ4", "100", "4.00")
    trade(api, "2026-03-10", "WXYZ4", "100", "5.50", side="sell")
    [line] = [row for row in SELL.splitlines() if "-BOVESPA " in row]
    half = line.replace("N2 100 ", "N2 50 ").replace("550,00 C", "275,00 C")

    apply(api, note_pdf([SELL.replace(line, chr(10).join([half, half]))]))

    assert june(api)["withholding_noted"] == "0.02"


def test_undoing_the_import_of_the_trades_drops_the_note_left_without_trades(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    bought(api, session_factory)
    apply(api, note_pdf([BUY]))
    with session_factory.begin() as session:
        portfolio = session.scalar(select(TradeRow.portfolio_id).limit(1))
        user = session.scalar(select(TradeRow.user_id).limit(1))
        imported = ImportRow(
            user_id=user,
            portfolio_id=portfolio,
            source="b3_movimentacao",
            file_name="extrato.xlsx",
            file_sha256="0" * 64,
            trades_read=2,
            trades_inserted=2,
        )
        session.add(imported)
        session.flush()
        session.execute(update(TradeRow).values(import_id=imported.id))
        import_id = imported.id

    assert api.delete(f"/imports/{import_id}", headers=WEB).status_code == 204

    assert notes(api) == []


# Lançar pela nota (ADR 0028): a linha sem lançamento vira compra ou venda, o código do
# título fica lembrado, desfazer apaga o criado e outro arquivo não duplica.

# Linhas da nota de compra: "ABCD11" e "EMPRESA INVENTADA ON NM".
FUND, STOCK = 0, 1
CSV_HEADER = b"data;ticker;operacao;quantidade;preco;custos;moeda\n"


def launch(found: dict[str, Any], tickers: dict[int, str]) -> list[dict[str, object]]:
    key = found["notes"][0]["key"]
    return [{"note": key, "line": line, "ticker": ticker} for line, ticker in tickers.items()]


def launched(api: TestClient, note_pdf: MakePdf) -> dict[str, Any]:
    content = note_pdf([BUY])
    response = send(api, content, launch(preview(api, content), {FUND: "ABCD11", STOCK: "WXYZ3"}))
    assert response.status_code == 201, response.text
    return response.json()  # type: ignore[no-any-return]


def test_missing_lines_suggest_the_code_the_note_brings(api: TestClient, note_pdf: MakePdf) -> None:
    sign_up(api)

    lines = preview(api, note_pdf([BUY]))["notes"][0]["lines"]

    assert [(line["status"], line["suggested_ticker"]) for line in lines] == [
        ("missing", "ABCD11"),
        ("missing", None),
    ]


def test_missing_lines_become_trades_with_their_fees(api: TestClient, note_pdf: MakePdf) -> None:
    sign_up(api)

    done = launched(api, note_pdf)

    assert (done["created"], done["trades"]) == (2, 2)
    assert saved(api) == {
        "ABCD11": ("2026-03-10", "4.99", False),
        "WXYZ3": ("2026-03-10", "0.25", False),
    }
    [note] = notes(api)
    assert note["trades"] == 2


def test_the_code_given_to_a_title_is_remembered_for_the_next_reading(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    launched(api, note_pdf)
    api.delete(f"{URL}/{notes(api)[0]['id']}", headers=WEB)

    line = preview(api, note_pdf([BUY]))["notes"][0]["lines"][STOCK]

    assert (line["ticker"], line["suggested_ticker"]) == ("WXYZ3", "WXYZ3")
    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()
    assert exported["note_titles"] == [{"title": "EMPRESA INVENTADA ON NM", "ticker": "WXYZ3"}]


def test_another_person_does_not_get_my_remembered_codes(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    launched(api, note_pdf)
    sign_up(api, "bia@example.com")

    line = preview(api, note_pdf([BUY]))["notes"][0]["lines"][STOCK]

    assert (line["ticker"], line["suggested_ticker"]) == (None, None)


def test_undoing_removes_the_trades_the_note_created(api: TestClient, note_pdf: MakePdf) -> None:
    sign_up(api)
    launched(api, note_pdf)

    response = api.delete(f"{URL}/{notes(api)[0]['id']}", headers=WEB)

    assert response.json() == {"restored": 0, "kept": 0, "dates_kept": False, "removed": 2}
    assert saved(api) == {}


def test_undoing_keeps_a_created_trade_the_person_corrected(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    launched(api, note_pdf)
    fund = next(t for t in api.get("/trades", headers=WEB).json() if t["ticker"] == "ABCD11")
    body = {k: fund[k] for k in ("trade_date", "ticker", "side", "quantity", "unit_price")}
    assert api.put(f"/trades/{fund['id']}", json={**body, "fees": "1.00"}, headers=WEB).is_success

    response = api.delete(f"{URL}/{notes(api)[0]['id']}", headers=WEB)

    assert (response.json()["removed"], response.json()["kept"]) == (1, 1)
    assert saved(api) == {"ABCD11": ("2026-03-10", "1.00", False)}


def test_a_matched_line_cannot_be_launched_again(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    trade(api, "2026-03-10", "ABCD11", "10", "100.00")
    content = note_pdf([BUY])

    response = send(api, content, launch(preview(api, content), {FUND: "ABCD11"}))

    assert response.status_code == 422
    assert len(api.get("/trades", headers=WEB).json()) == 1


def test_a_choice_needs_either_a_trade_or_a_code(api: TestClient, note_pdf: MakePdf) -> None:
    sign_up(api)
    content = note_pdf([BUY])
    key = preview(api, content)["notes"][0]["key"]

    response = send(api, content, [{"note": key, "line": 0}])

    assert response.status_code == 422


def test_a_sale_without_the_shares_is_refused_with_the_reason(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    content = note_pdf([SELL])
    found = preview(api, content)
    lines = found["notes"][0]["lines"]
    key = found["notes"][0]["key"]
    choices = [{"note": key, "line": i, "ticker": "ABCD11"} for i in range(len(lines))]

    response = send(api, content, choices)

    assert response.status_code == 422
    assert "Lance antes as compras" in response.json()["detail"]
    assert api.get("/trades", headers=WEB).json() == []


def test_a_trade_a_day_off_gets_the_fees_when_the_note_names_the_asset(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    fund = trade(api, "2026-03-11", "ABCD11", "10", "100.00")  # digitado um dia depois

    line = preview(api, note_pdf([BUY]))["notes"][0]["lines"][FUND]

    assert (line["status"], line["near"], line["trade_ids"]) == ("matched", True, [fund])


def test_a_statement_trade_a_few_days_off_is_offered_for_a_line_without_the_code(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    stock = trade(api, "2026-03-13", "WXYZ3", "5", "10.00")  # liquidação um dia depois
    came_settled(session_factory, stock)

    line = preview(api, note_pdf([BUY]))["notes"][0]["lines"][STOCK]

    assert (line["status"], line["near"], line["trade_ids"]) == ("ambiguous", True, [stock])


def test_a_trade_file_does_not_repeat_a_trade_the_note_created(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    launched(api, note_pdf)
    csv = (
        b"data;ticker;operacao;quantidade;preco;custos;moeda\n"
        b"10/03/2026;ABCD11;compra;10;100,00;0;BRL\n"
    )

    response = api.post("/imports", files={"file": ("n.csv", csv, "text/csv")}, headers=WEB)

    assert response.status_code == 201, response.text
    assert response.json()["inserted"] == 0
    assert saved(api)["ABCD11"] == ("2026-03-10", "4.99", False)
    assert len(api.get("/trades", headers=WEB).json()) == 2


def test_choices_text_is_still_validated_as_json(api: TestClient, note_pdf: MakePdf) -> None:
    sign_up(api)
    content = note_pdf([BUY])
    preview(api, content)

    response = api.post(
        URL,
        files={"file": ("nota.pdf", content, "application/pdf")},
        data={"assignments": json.dumps([{"note": "x", "line": 0, "ticker": "ABCD11"}])},
        headers=WEB,
    )

    assert response.status_code == 422


def test_undoing_keeps_a_created_trade_that_a_trade_file_confirmed(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    launched(api, note_pdf)
    csv = CSV_HEADER + b"10/03/2026;ABCD11;compra;10;100,00;0;BRL\n"
    assert api.post("/imports", files={"file": ("n.csv", csv, "text/csv")}, headers=WEB).is_success

    response = api.delete(f"{URL}/{notes(api)[0]['id']}", headers=WEB)

    assert response.json()["removed"] == 1
    assert saved(api) == {"ABCD11": ("2026-03-10", "0.00", False)}


def test_a_same_trade_days_later_in_a_trade_file_is_another_trade(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    launched(api, note_pdf)
    csv = CSV_HEADER + b"13/03/2026;ABCD11;compra;10;100,00;0;BRL\n"

    response = api.post("/imports", files={"file": ("n.csv", csv, "text/csv")}, headers=WEB)

    assert response.json()["inserted"] == 1


def test_a_line_with_a_trade_nearby_cannot_be_launched(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    stock = trade(api, "2026-03-13", "WXYZ3", "5", "10.00")
    came_settled(session_factory, stock)
    content = note_pdf([BUY])

    response = send(api, content, launch(preview(api, content), {STOCK: "WXYZ3"}))

    assert response.status_code == 422
    assert len(api.get("/trades", headers=WEB).json()) == 1


def sized(api: TestClient) -> dict[str, tuple[str, str, str]]:
    return {
        t["ticker"]: (t["quantity"], t["unit_price"], t["fees"])
        for t in api.get("/trades", headers=WEB).json()
    }


def link(
    found: dict[str, Any], line: int, trade_id: str, *, adjust: bool
) -> list[dict[str, object]]:
    key = found["notes"][0]["key"]
    return [{"note": key, "line": line, "trade_id": trade_id, "adjust": adjust}]


def test_a_line_with_another_quantity_offers_the_trade_to_link_by_hand(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    fund = trade(api, "2026-03-11", "ABCD11", "9", "100.00")

    found = preview(api, note_pdf([BUY]))

    line = found["notes"][0]["lines"][FUND]
    assert (line["status"], line["reason"], line["trade_ids"]) == ("missing", "different", [fund])
    assert [t["id"] for t in found["trades"]] == [fund]


def test_linking_by_hand_gives_the_fees_and_keeps_the_quantity(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    fund = trade(api, "2026-03-10", "ABCD11", "9", "100.00")
    content = note_pdf([BUY])

    response = send(api, content, link(preview(api, content), FUND, fund, adjust=False))

    assert response.status_code == 201, response.text
    assert sized(api)["ABCD11"] == ("9", "100", "4.99")


def test_linking_with_the_note_values_corrects_the_trade_and_undo_restores_it(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    fund = trade(api, "2026-03-10", "ABCD11", "9", "99.50")
    content = note_pdf([BUY])

    response = send(api, content, link(preview(api, content), FUND, fund, adjust=True))

    assert response.status_code == 201, response.text
    assert response.json()["adjusted"] == 1
    assert sized(api)["ABCD11"] == ("10", "100", "4.99")
    undone = api.delete(f"{URL}/{notes(api)[0]['id']}", headers=WEB)
    assert undone.json()["restored"] == 1
    assert sized(api)["ABCD11"] == ("9", "99.5", "0.00")


def test_applying_an_adjusted_note_again_keeps_the_correction(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    fund = trade(api, "2026-03-10", "ABCD11", "9", "99.50")
    content = note_pdf([BUY])
    assert send(api, content, link(preview(api, content), FUND, fund, adjust=True)).is_success

    again = apply(api, content)

    assert again["trades"] == 1
    assert sized(api)["ABCD11"] == ("10", "100", "4.99")
    api.delete(f"{URL}/{notes(api)[0]['id']}", headers=WEB)
    assert sized(api)["ABCD11"] == ("9", "99.5", "0.00")


def test_undo_keeps_a_quantity_the_person_changed_after_the_note(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    fund = trade(api, "2026-03-10", "ABCD11", "9", "99.50")
    content = note_pdf([BUY])
    assert send(api, content, link(preview(api, content), FUND, fund, adjust=True)).is_success
    body = {"trade_date": "2026-03-10", "ticker": "ABCD11", "side": "buy", "unit_price": "100.00"}
    changed = {**body, "quantity": "11", "fees": "4.99"}
    assert api.put(f"/trades/{fund}", json=changed, headers=WEB).is_success

    api.delete(f"{URL}/{notes(api)[0]['id']}", headers=WEB)

    assert sized(api)["ABCD11"] == ("11", "100", "0.00")


def test_a_matched_line_cannot_ask_for_the_note_values(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    fund, _ = bought(api, session_factory)
    content = note_pdf([BUY])

    response = send(api, content, link(preview(api, content), FUND, fund, adjust=True))

    assert response.status_code == 422


def test_a_correction_that_breaks_a_later_sale_is_refused(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    fund = trade(api, "2026-03-10", "ABCD11", "12", "100.00")
    trade(api, "2026-04-01", "ABCD11", "11", "110.00", side="sell")
    content = note_pdf([BUY])

    response = send(api, content, link(preview(api, content), FUND, fund, adjust=True))

    assert response.status_code == 422
    assert "histórico não fecha" in response.json()["detail"]
    assert sized(api)["ABCD11"] == ("12", "100", "0.00")
    assert notes(api) == []


def test_another_person_trade_cannot_be_linked(api: TestClient, note_pdf: MakePdf) -> None:
    sign_up(api, "bia@example.com")
    theirs = trade(api, "2026-03-10", "ABCD11", "9", "100.00")
    sign_up(api)
    trade(api, "2026-03-10", "ABCD11", "9", "100.00")
    content = note_pdf([BUY])

    response = send(api, content, link(preview(api, content), FUND, theirs, adjust=False))

    assert response.status_code == 422


def test_the_export_has_the_quantity_and_price_the_note_corrected(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    fund = trade(api, "2026-03-10", "ABCD11", "9", "99.50")
    content = note_pdf([BUY])
    assert send(api, content, link(preview(api, content), FUND, fund, adjust=True)).is_success

    exported = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    [changed] = exported["brokerage_notes"][0]["trades"]
    values = ("previous_quantity", "applied_quantity", "previous_price", "applied_price")
    assert [changed[name] for name in values] == [
        "9.0000000000",
        "10.0000000000",
        "99.50000000",
        "100.00000000",
    ]


RIGHTS = BUY.replace("EMPRESA INVENTADA ON NM #", "EMPRESA INVENTADA DO 11,55 #")


def test_a_subscription_right_line_is_left_out_and_the_note_still_applies(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    trade(api, "2026-03-10", "ABCD11", "10", "100.00")
    content = note_pdf([RIGHTS])
    found = preview(api, content)
    line = found["notes"][0]["lines"][STOCK]
    assert (line["status"], line["reason"], line["trade_ids"]) == ("missing", "rights", [])

    response = send(api, content, matched(found))

    assert response.status_code == 201, response.text
    [note] = notes(api)
    assert (note["trades"], note["left_out"], note["rights_left_out"]) == (1, 1, 1)


def test_a_subscription_right_line_cannot_be_launched_yet(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    content = note_pdf([RIGHTS])

    response = send(api, content, launch(preview(api, content), {STOCK: "WXYZ1"}))

    assert response.status_code == 422
    assert "Direito ou recibo de subscrição" in response.json()["detail"]
    assert api.get("/trades", headers=WEB).json() == []


def test_a_note_with_everything_applied_has_nothing_left_out(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    bought(api, session_factory)

    apply(api, note_pdf([BUY]))

    [note] = notes(api)
    assert (note["left_out"], note["rights_left_out"]) == (0, 0)


def test_adjusting_needs_the_code_of_the_asset_in_the_note(
    api: TestClient, note_pdf: MakePdf
) -> None:
    sign_up(api)
    stock = trade(api, "2026-03-10", "WXYZ3", "4", "10.00")
    content = note_pdf([BUY])
    found = preview(api, content)
    assert found["notes"][0]["lines"][STOCK]["trade_ids"] == [stock]

    response = send(api, content, link(found, STOCK, stock, adjust=True))

    assert response.status_code == 422
    assert "código" in response.json()["detail"]
    assert sized(api)["WXYZ3"] == ("4", "10", "0.00")


def test_reading_the_pdfs_holds_no_database_connection(
    api: TestClient,
    session_factory: sessionmaker[Session],
    note_pdf: MakePdf,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Ler muitos PDFs passa de 1 min: com a transação do login aberta, o Postgres a encerra
    (`idle_in_transaction_session_timeout`) e a consulta seguinte dá erro 500."""
    sign_up(api)
    bought(api, session_factory)
    pool = session_factory.kw["bind"].pool
    held: list[int] = []
    real = cases.read_files

    def spy(*args: Any, **kwargs: Any) -> list[cases.FileRead]:
        held.append(pool.checkedout())
        return real(*args, **kwargs)

    monkeypatch.setattr(cases, "read_files", spy)
    content = note_pdf([BUY])

    apply(api, content)

    assert held == [0, 0]  # a prévia e a gravação
    assert saved(api)["ABCD11"] == ("2026-03-10", "4.99", False)


def test_a_portfolio_of_someone_else_is_refused_before_reading(
    api: TestClient, note_pdf: MakePdf, monkeypatch: pytest.MonkeyPatch
) -> None:
    sign_up(api)
    read: list[int] = []
    monkeypatch.setattr(cases, "read_files", lambda *a, **k: read.append(1) or [])
    headers = {**WEB, "x-carteira-portfolio": str(uuid.uuid4())}

    response = api.post(f"{URL}/preview", files=upload(note_pdf([BUY])), headers=headers)

    assert response.status_code == 404
    assert read == []


def test_the_asset_history_shows_the_note_and_how_its_costs_were_split(
    api: TestClient, session_factory: sessionmaker[Session], note_pdf: MakePdf
) -> None:
    sign_up(api)
    bought(api, session_factory)
    apply(api, note_pdf([BUY]))

    rows = api.get("/portfolio/assets/ABCD11/history", headers=WEB).json()

    [buy] = [row for row in rows if row["kind"] == "buy"]
    assert buy["fees"] == "4.99"
    assert buy["note"] == {
        "number": "1001",
        "trade_date": "2026-03-10",
        "costs": "5.24",
        "operations": 2,
    }
    manual = trade(api, "2026-03-20", "ABCD11", "1", "100.00")
    rows = api.get("/portfolio/assets/ABCD11/history", headers=WEB).json()
    assert next(row for row in rows if row["id"] == manual)["note"] is None
