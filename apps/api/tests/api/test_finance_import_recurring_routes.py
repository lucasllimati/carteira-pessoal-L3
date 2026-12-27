"""Importação e lançamentos recorrentes: a linha do extrato que um recorrente já lançou não
entra em dobro (prévia avisa, importação deixa de fora, a pessoa pode importar mesmo
assim). Dados sintéticos."""

from datetime import date
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

from carteira.api.deps import today as today_dependency

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
TODAY = date(2026, 12, 22)


@pytest.fixture(autouse=True)
def fixed_today(api: TestClient) -> Any:
    api.app.dependency_overrides[today_dependency] = lambda: TODAY  # type: ignore[attr-defined]
    yield
    api.app.dependency_overrides.pop(today_dependency, None)  # type: ignore[attr-defined]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201


def account(api: TestClient, name: str = "Conta Inter") -> str:
    body = {"name": name, "institution": "inter", "opening_date": "2026-01-01"}
    response = api.post("/finance/accounts", json=body, headers=WEB)
    assert response.status_code == 201, response.text
    return str(response.json()["id"])


def rent(api: TestClient, account_id: str, month: str = "2026-11", **extra: Any) -> str:
    """Um recorrente (aluguel de R$ 1.500, dia 5) já lançado no mês."""
    body: dict[str, Any] = {
        "description": "Aluguel",
        "account_id": account_id,
        "amount": "-1500.00",
        "day": 5,
        "every_months": 1,
        "start": "2026-10",
    } | extra
    created = api.post("/finance/recurring", json=body, headers=WEB)
    assert created.status_code == 201, created.text
    recurring_id = str(created.json()["id"])
    posted = api.post(f"/finance/recurring/{recurring_id}/post", json={"month": month}, headers=WEB)
    assert posted.status_code == 201, posted.text
    return recurring_id


def ofx(*rows: tuple[str, str, str, str], number: str = "55555-1") -> bytes:
    """Extrato fictício: (FITID, dia de novembro, valor, memo) por linha."""
    body = "".join(
        f"<STMTTRN><DTPOSTED>202611{day}<TRNAMT>{amount}<FITID>{fitid}<MEMO>{memo}</STMTTRN>"
        for fitid, day, amount, memo in rows
    )
    head = f"<OFX><STMTRS><CURDEF>BRL<BANKACCTFROM><ACCTID>{number}</BANKACCTFROM>"
    return f"{head}<BANKTRANLIST>{body}</BANKTRANLIST></STMTRS></OFX>".encode()


RENT = ("A1", "06", "-1500,00", "ALUGUEL APTO")  # o banco debitou um dia depois
BAKERY = ("A2", "10", "-42,00", "PADARIA")


def send(
    api: TestClient, account_id: str, content: bytes, *, preview: bool = False, **form: str
) -> Any:
    path = "/finance/imports/preview" if preview else "/finance/imports"
    return api.post(
        path,
        data={"account_id": account_id} | form,
        files={"file": ("x.ofx", content, "application/octet-stream")},
        headers=WEB,
    )


def descriptions(api: TestClient, month: str = "2026-11") -> list[str]:
    response = api.get("/finance/transactions", params={"month": month}, headers=WEB)
    assert response.status_code == 200, response.text
    return sorted(t["description"] for t in response.json())


def test_the_preview_marks_the_line_a_recurring_entry_already_posted(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)

    body = send(api, bank, ofx(RENT, BAKERY), preview=True).json()

    rows = {row["description"]: row for row in body["rows"]}
    assert rows["ALUGUEL APTO"]["recurring"] == {
        "description": "Aluguel",
        "posted_on": "2026-11-05",
        "amount": "-1500.00",
    }
    assert rows["PADARIA"]["recurring"] is None
    assert rows["ALUGUEL APTO"]["duplicate"] is False


def test_the_import_leaves_that_line_out_by_default(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)

    response = send(api, bank, ofx(RENT, BAKERY))

    assert response.status_code == 201, response.text
    result = response.json()
    assert (result["read"], result["inserted"], result["recurring_skipped"]) == (2, 1, 1)
    assert result["duplicates"] == 0
    assert descriptions(api) == ["Aluguel", "PADARIA"]  # o do recorrente e a padaria, sem dobro


def test_the_person_can_import_it_anyway(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)

    result = send(api, bank, ofx(RENT, BAKERY), skip_recurring="false").json()

    assert (result["inserted"], result["recurring_skipped"]) == (2, 0)
    assert descriptions(api) == ["ALUGUEL APTO", "Aluguel", "PADARIA"]


def test_the_recurring_month_stays_posted_after_the_import(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    recurring_id = rent(api, bank)
    send(api, bank, ofx(RENT))

    occurrences = api.get("/finance/recurring/due", params={"month": "2026-11"}, headers=WEB).json()
    assert [(o["recurring_id"], o["state"]) for o in occurrences] == [(recurring_id, "posted")]


def test_a_far_date_a_far_amount_or_the_other_direction_is_a_new_line(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)
    lines = (
        ("B1", "20", "-1500,00", "OUTRO MES"),  # 15 dias depois
        ("B2", "05", "-1800,00", "VALOR LONGE"),  # 20% a mais
        ("B3", "05", "1500,00", "ESTORNO"),  # entrada
    )

    body = send(api, bank, ofx(*lines), preview=True).json()

    assert [row["recurring"] for row in body["rows"]] == [None, None, None]
    assert send(api, bank, ofx(*lines)).json()["inserted"] == 3


def test_the_amount_may_differ_a_little(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)

    body = send(api, bank, ofx(("C1", "05", "-1540,00", "ALUGUEL + CONDOMINIO")), preview=True)

    assert body.json()["rows"][0]["recurring"]["description"] == "Aluguel"


def test_a_typed_entry_with_the_same_amount_also_counts(api: TestClient) -> None:
    """Sem recorrente por trás, vale o valor exato a até 3 dias, e dá para importar assim mesmo."""
    sign_up(api)
    bank = account(api)
    typed = {
        "account_id": bank,
        "posted_on": "2026-11-05",
        "amount": "-1500.00",
        "description": "Aluguel",
    }
    assert api.post("/finance/transactions", json=typed, headers=WEB).status_code == 201

    body = send(api, bank, ofx(RENT), preview=True).json()

    assert body["rows"][0]["recurring"]["description"] == "Aluguel"
    assert send(api, bank, ofx(RENT), skip_recurring="false").json()["inserted"] == 1


def test_another_account_is_not_matched(api: TestClient) -> None:
    sign_up(api)
    main, other = account(api), account(api, "Conta Nubank")
    rent(api, main)

    body = send(api, other, ofx(RENT, number="99999-9"), preview=True).json()

    assert body["rows"][0]["recurring"] is None


def test_deleting_the_posted_entry_frees_the_line(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)
    (posted,) = api.get("/finance/transactions", params={"month": "2026-11"}, headers=WEB).json()
    assert api.delete(f"/finance/transactions/{posted['id']}", headers=WEB).status_code == 204

    body = send(api, bank, ofx(RENT), preview=True).json()

    assert body["rows"][0]["recurring"] is None


def test_an_entry_the_bank_line_already_covers_does_not_take_another(api: TestClient) -> None:
    """O lançamento do recorrente e o do extrato já estão em dobro (de antes): uma linha
    parecida que chega agora é outra coisa, não o par do recorrente."""
    sign_up(api)
    bank = account(api)
    rent(api, bank)
    assert send(api, bank, ofx(RENT), skip_recurring="false").json()["inserted"] == 1

    later = ofx(("D1", "07", "-1490,00", "OUTRA COBRANCA"))
    body = send(api, bank, later, preview=True).json()

    assert body["rows"][0]["recurring"] is None


def test_the_same_file_again_changes_nothing(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)
    content = ofx(RENT, BAKERY)
    assert send(api, bank, content).json()["inserted"] == 1

    again = send(api, bank, content).json()

    assert again["already_imported"] is True
    assert descriptions(api) == ["Aluguel", "PADARIA"]


def test_a_file_whose_lines_were_all_left_out_is_still_recorded(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)
    only_rent = ofx(RENT)

    first = send(api, bank, only_rent).json()
    assert (first["inserted"], first["recurring_skipped"]) == (0, 1)

    assert send(api, bank, only_rent).json()["already_imported"] is True


def test_undoing_the_import_and_importing_again_without_the_option_brings_the_line_back(
    api: TestClient,
) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)
    first = send(api, bank, ofx(RENT, BAKERY)).json()
    assert descriptions(api) == ["Aluguel", "PADARIA"]

    undone = api.delete(f"/finance/imports/{first['import_id']}", headers=WEB)
    assert undone.status_code in (200, 204)
    again = send(api, bank, ofx(RENT, BAKERY), skip_recurring="false").json()

    assert (again["inserted"], again["recurring_skipped"]) == (2, 0)
    assert descriptions(api) == ["ALUGUEL APTO", "Aluguel", "PADARIA"]


def test_the_entry_is_not_remembered_between_separate_imports(api: TestClient) -> None:
    # Limite conhecido e documentado: a linha deixada de fora não é gravada, então o vínculo
    # com o lançamento do recorrente só vale dentro de um pedido (arquivo único ou lote).
    sign_up(api)
    bank = account(api)
    rent(api, bank)

    first = send(api, bank, ofx(("G1", "06", "-1500,00", "ALUGUEL A"))).json()
    second = send(api, bank, ofx(("G2", "07", "-1500,00", "ALUGUEL B"))).json()

    assert (first["inserted"], first["recurring_skipped"]) == (0, 1)
    assert (second["inserted"], second["recurring_skipped"]) == (0, 1)


def test_a_bank_line_imported_before_covers_the_entry_even_far_from_the_new_file(
    api: TestClient,
) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)  # lançado em 05/11
    already = ofx(("S1", "11", "-1500,00", "ALUGUEL"))  # 6 dias depois do lançamento
    assert send(api, bank, already, skip_recurring="false").status_code == 201

    # Linha nova 4 dias antes do lançamento: o arquivo fica a mais de 7 dias da linha já
    # importada, mas o lançamento já tem a sua linha e não leva outra.
    body = send(api, bank, ofx(("N1", "01", "-1500,00", "OUTRA COBRANCA")), preview=True).json()

    assert body["rows"][0]["recurring"] is None


def test_two_entries_with_the_same_amount_are_paired_the_same_in_preview_and_import(
    api: TestClient,
) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank, description="Assinatura A", amount="-39.90")
    rent(api, bank, description="Assinatura B", amount="-39.90")
    content = ofx(("D1", "06", "-39,90", "ASSIN 1"), ("D2", "07", "-39,90", "ASSIN 2"))

    first = send(api, bank, content, preview=True).json()
    second = send(api, bank, content, preview=True).json()
    names = [row["recurring"]["description"] for row in first["rows"]]

    assert sorted(names) == ["Assinatura A", "Assinatura B"]
    assert names == [row["recurring"]["description"] for row in second["rows"]]
    result = send(api, bank, content).json()
    assert (result["inserted"], result["recurring_skipped"]) == (0, 2)


def test_a_value_that_is_not_a_boolean_is_refused(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)

    assert send(api, bank, ofx(RENT), skip_recurring="talvez").status_code == 422


# --- Em lote ----------------------------------------------------------------------------


def batch(
    api: TestClient, account_id: str, contents: list[bytes], *, preview: bool = False, **form: str
) -> Any:
    files = [
        ("files", (f"f{i}.ofx", c, "application/octet-stream")) for i, c in enumerate(contents)
    ]
    url = "/finance/imports/batch/preview" if preview else "/finance/imports/batch"
    return api.post(
        url, data={"account_id": account_id, "accounts": ""} | form, files=files, headers=WEB
    )


def test_the_batch_marks_and_skips_too(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)

    previewed = batch(api, bank, [ofx(RENT, BAKERY)], preview=True).json()
    assert [r["recurring"] is not None for r in previewed[0]["preview"]["rows"]] == [True, False]

    done = batch(api, bank, [ofx(RENT, BAKERY)]).json()
    assert (done[0]["result"]["inserted"], done[0]["result"]["recurring_skipped"]) == (1, 1)
    assert descriptions(api) == ["Aluguel", "PADARIA"]


def test_the_batch_can_import_everything(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)

    done = batch(api, bank, [ofx(RENT, BAKERY)], skip_recurring="false").json()

    assert (done[0]["result"]["inserted"], done[0]["result"]["recurring_skipped"]) == (2, 0)


def test_one_recurring_entry_covers_only_one_line_of_the_batch(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)
    first = ofx(("E1", "06", "-1500,00", "ALUGUEL"))
    second = ofx(("E2", "07", "-1500,00", "ALUGUEL DE NOVO"))  # outra cobrança de verdade

    previewed = batch(api, bank, [first, second], preview=True).json()
    marks = [item["preview"]["rows"][0]["recurring"] is not None for item in previewed]
    assert marks == [True, False]

    done = batch(api, bank, [first, second]).json()
    assert [item["result"]["recurring_skipped"] for item in done] == [1, 0]
    assert [item["result"]["inserted"] for item in done] == [0, 1]


def test_the_batch_refuses_a_value_that_is_not_a_boolean(api: TestClient) -> None:
    sign_up(api)
    bank = account(api)

    assert batch(api, bank, [ofx(RENT)], skip_recurring="talvez").status_code == 422


def test_the_same_payment_in_two_overlapping_files_is_left_out_both_times(
    api: TestClient,
) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)
    first = ofx(RENT, BAKERY)
    second = ofx(RENT, ("A3", "12", "-10,00", "BANCA"))  # o mesmo aluguel (mesmo FITID) e uma nova

    previewed = batch(api, bank, [first, second], preview=True).json()
    rows = [item["preview"]["rows"] for item in previewed]
    assert [r["recurring"] is not None for r in rows[0]] == [True, False]
    assert [(r["duplicate"], r["recurring"]) for r in rows[1]] == [(True, None), (False, None)]

    done = batch(api, bank, [first, second]).json()
    summary = [
        (i["result"]["inserted"], i["result"]["recurring_skipped"], i["result"]["duplicates"])
        for i in done
    ]
    assert summary == [(1, 1, 0), (1, 0, 1)]
    assert descriptions(api) == ["Aluguel", "BANCA", "PADARIA"]


def test_a_refused_file_does_not_take_the_recurring_entry_of_the_next_one(
    api: TestClient,
) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)
    wrong_currency = ofx(RENT).replace(b"BRL", b"USD")
    good = ofx(("B1", "06", "-1500,00", "ALUGUEL"))

    previewed = batch(api, bank, [wrong_currency, good], preview=True).json()
    assert previewed[0]["preview"]["currency_mismatch"] is True
    assert previewed[1]["preview"]["rows"][0]["recurring"] is not None

    done = batch(api, bank, [wrong_currency, good]).json()
    assert done[0]["error"]
    assert done[0]["result"] is None
    assert done[1]["result"]["recurring_skipped"] == 1


def test_a_file_imported_before_does_not_take_the_recurring_entry_of_the_next_one(
    api: TestClient,
) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)
    old = ofx(RENT, BAKERY)
    assert send(api, bank, old).status_code == 201  # o aluguel ficou de fora
    new = ofx(("C1", "07", "-1500,00", "ALUGUEL NOVO"))

    previewed = batch(api, bank, [old, new], preview=True).json()
    assert previewed[0]["preview"]["already_imported"] is True
    assert previewed[1]["preview"]["rows"][0]["recurring"] is not None

    done = batch(api, bank, [old, new]).json()
    assert done[0]["result"]["already_imported"] is True
    assert (done[1]["result"]["inserted"], done[1]["result"]["recurring_skipped"]) == (0, 1)


# --- Isolamento ---------------------------------------------------------------------------


def test_another_persons_recurring_entries_never_mark_my_lines(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    rent(api, account(api))

    sign_up(api, "bia@example.com")
    bank = account(api)

    body = send(api, bank, ofx(RENT), preview=True).json()
    assert body["rows"][0]["recurring"] is None
    result = send(api, bank, ofx(RENT)).json()
    assert (result["inserted"], result["recurring_skipped"]) == (1, 0)


def test_another_persons_account_is_not_found_even_with_the_option(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    ana_bank = account(api)
    rent(api, ana_bank)

    sign_up(api, "bia@example.com")

    assert send(api, ana_bank, ofx(RENT), skip_recurring="true").status_code == 404
    assert send(api, ana_bank, ofx(RENT), preview=True).status_code == 404
    assert batch(api, ana_bank, [ofx(RENT)], skip_recurring="true").status_code == 404
    assert batch(api, ana_bank, [ofx(RENT)], preview=True).status_code == 404


def test_the_audit_trail_counts_the_lines_left_out_without_naming_them(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    bank = account(api)
    rent(api, bank)

    assert send(api, bank, ofx(RENT, BAKERY)).status_code == 201

    with session_factory() as session:
        details = [
            row[0]
            for row in session.execute(
                text("SELECT detail FROM audit_events WHERE action = 'finance.import'")
            )
        ]
    assert details == ["extrato OFX: 1 lançamento novo, 1 de fora (já lançado)"]
