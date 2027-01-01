"""Conta e privacidade (LGPD): exportar, sair dos outros dispositivos e apagar (banco real)."""

from collections.abc import Callable
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Engine, text

from carteira.core.security import hash_token

pytestmark = pytest.mark.integration

WEB = {"x-carteira-client": "web"}
PASSWORD = "cavalo bateria grampo correto"
COOKIE = "carteira_session"
LENDING_NOTE = (
    Path(__file__).parents[1] / "fixtures" / "sinacor" / "nota-emprestimo.txt"
).read_text(encoding="utf-8")
CSV = "\n".join(
    [
        "data;ticker;operacao;quantidade;preco;custos",
        "10/01/2026;ITSA4;compra;100;10,00;1,50",
        "12/01/2026;ITSA4;venda;40;12,00;0",
    ]
).encode()


def sign_up(api: TestClient, email: str) -> str:
    api.cookies.clear()
    response = api.post("/auth/register", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 201
    return str(api.cookies.get(COOKIE))


def sign_in(api: TestClient, email: str) -> str:
    api.cookies.clear()
    response = api.post("/auth/login", json={"email": email, "password": PASSWORD}, headers=WEB)
    assert response.status_code == 200
    return str(api.cookies.get(COOKIE))


def use_session(api: TestClient, token: str) -> None:
    api.cookies.clear()
    api.cookies.set(COOKIE, token)


def import_csv(api: TestClient) -> None:
    response = api.post("/imports", files={"file": ("c.csv", CSV, "text/csv")}, headers=WEB)
    assert response.status_code == 201, response.text


def revoke_others(api: TestClient, password: str = PASSWORD) -> tuple[int, object]:
    response = api.post("/account/sessions/revoke-others", json={"password": password}, headers=WEB)
    return response.status_code, response.json() if response.content else None


def delete_account(api: TestClient, password: str = PASSWORD, confirmation: str = "APAGAR") -> int:
    response = api.post(
        "/account/delete",
        json={"password": password, "confirmation": confirmation},
        headers=WEB,
    )
    return response.status_code


# --- exportar ---------------------------------------------------------------------------


def test_export_has_account_imports_and_trades_as_decimal_strings(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    import_csv(api)

    response = api.post("/account/export", json={"password": PASSWORD}, headers=WEB)

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    assert response.headers["content-disposition"].startswith(
        'attachment; filename="carteira-export-'
    )
    body = response.json()
    assert body["format"] == "carteira-export"
    assert body["version"] == 94
    assert body["tax_opening_losses"] == []
    assert body["watchlist"] == []
    assert body["asset_settings"] == []
    assert body["holdings"] == []
    assert body["holding_entries"] == []
    assert body["subscription_rights"] == []
    assert body["corporate_events"] == []
    assert body["reserve_goals"] == []
    assert body["income_events"] == []
    assert body["asset_classes"] == []
    assert body["allocation_targets"] == []
    assert [item["action"] for item in body["activity"]] == ["import.created"]
    assert body["account"]["email"] == "ana@example.com"
    assert [item["file_name"] for item in body["imports"]] == ["c.csv"]
    assert [(t["side"], t["quantity"], t["fees"]) for t in body["trades"]] == [
        ("buy", "100", "1.50"),
        ("sell", "40", "0.00"),
    ]
    assert [(t["unit_price"], t["currency"]) for t in body["trades"]] == [
        ("10", "BRL"),
        ("12", "BRL"),
    ]
    import_id = body["imports"][0]["id"]
    assert {t["import_id"] for t in body["trades"]} == {import_id}
    assert set(body["sessions"][0]) == {
        "created_at",
        "last_seen_at",
        "expires_at",
        "device",
        "current",
    }


def test_export_needs_the_password(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    import_csv(api)

    missing = api.post("/account/export", json={}, headers=WEB)
    wrong = api.post("/account/export", json={"password": "senha errada demais"}, headers=WEB)
    right = api.post("/account/export", json={"password": PASSWORD}, headers=WEB)

    assert missing.status_code == 422
    assert wrong.status_code == 403
    assert "ITSA4" not in missing.text + wrong.text  # nada de dado na recusa
    assert right.status_code == 200
    assert right.json()["trades"]


def test_the_cookie_alone_no_longer_downloads_the_data(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    import_csv(api)

    response = api.get("/account/export", headers=WEB)

    assert response.status_code == 405
    assert "ITSA4" not in response.text


def test_export_limits_password_guesses(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    import_csv(api)
    for _ in range(5):
        wrong = api.post("/account/export", json={"password": "senha errada demais"}, headers=WEB)
        assert wrong.status_code == 403

    blocked = api.post("/account/export", json={"password": PASSWORD}, headers=WEB)

    assert blocked.status_code == 429
    assert "ITSA4" not in blocked.text
    assert api.get("/auth/me").status_code == 200


def test_export_is_recorded_in_the_activity(api: TestClient) -> None:
    sign_up(api, "ana@example.com")

    api.post("/account/export", json={"password": PASSWORD}, headers=WEB)
    activity = api.get("/account/activity", headers=WEB).json()

    assert activity[0]["action"] == "account.exported"
    assert "ITSA4" not in str(activity)


def test_export_flags_only_the_session_in_use(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    sign_in(api, "ana@example.com")

    sessions = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()[
        "sessions"
    ]

    assert sorted(item["current"] for item in sessions) == [False, True]


def test_export_writes_plain_decimals_even_for_tiny_or_zero_values(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    bonus = (
        b"data;ticker;operacao;quantidade;preco;custos\n10/01/2026;ITSA4;compra;0,0000001;0,00;0"
    )
    response = api.post("/imports", files={"file": ("b.csv", bonus, "text/csv")}, headers=WEB)
    assert response.status_code == 201, response.text

    trade = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()["trades"][
        0
    ]

    assert (trade["quantity"], trade["unit_price"], trade["fees"]) == ("0.0000001", "0", "0.00")


def test_export_never_contains_secrets_or_internal_keys(api: TestClient) -> None:
    token = sign_up(api, "ana@example.com")
    import_csv(api)

    response = api.post("/account/export", json={"password": PASSWORD}, headers=WEB)

    assert response.status_code == 200
    raw = response.text
    assert "ITSA4" in raw
    for forbidden in ("password", "argon2", "token", "dedupe", token, hash_token(token)):
        assert forbidden not in raw


def test_export_only_has_the_signed_in_users_data(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    import_csv(api)
    sign_up(api, "bia@example.com")

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert body["account"]["email"] == "bia@example.com"
    assert body["imports"] == []
    assert body["trades"] == []
    assert len(body["sessions"]) == 1


# --- sair dos outros dispositivos -------------------------------------------------------


def test_revoke_others_keeps_this_device_and_drops_the_rest(api: TestClient) -> None:
    phone = sign_up(api, "ana@example.com")
    laptop = sign_in(api, "ana@example.com")
    here = sign_in(api, "ana@example.com")

    assert revoke_others(api) == (200, {"revoked": 2})

    assert api.get("/auth/me").status_code == 200
    for other in (phone, laptop):
        use_session(api, other)
        assert api.get("/auth/me").status_code == 401
    use_session(api, here)
    assert api.get("/auth/me").status_code == 200


def test_revoke_others_never_touches_another_users_sessions(api: TestClient) -> None:
    bia = sign_up(api, "bia@example.com")
    sign_up(api, "ana@example.com")

    assert revoke_others(api) == (200, {"revoked": 0})

    use_session(api, bia)
    assert api.get("/auth/me").status_code == 200


def test_revoke_others_requires_the_password(api: TestClient) -> None:
    other_device = sign_up(api, "ana@example.com")
    here = sign_in(api, "ana@example.com")

    status, _ = revoke_others(api, password="senha errada demais")

    # Só o cookie (ex.: roubado) não basta para expulsar o dono dos outros aparelhos.
    assert status == 403
    use_session(api, other_device)
    assert api.get("/auth/me").status_code == 200
    use_session(api, here)


def test_password_checks_share_one_limit_per_user(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    for _ in range(3):
        assert delete_account(api, password="senha errada demais") == 403
    for _ in range(2):
        assert revoke_others(api, password="senha errada demais")[0] == 403

    assert revoke_others(api)[0] == 429
    assert delete_account(api) == 429


def test_login_flood_cannot_reset_the_password_check_limit(
    api: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    from carteira.api import throttle  # noqa: PLC0415

    monkeypatch.setattr(throttle, "MAX_TRACKED_KEYS", 3)
    token = sign_up(api, "ana@example.com")
    for _ in range(5):
        assert delete_account(api, password="senha errada demais") == 403
    for index in range(10):  # chaves novas no limitador de login (descarta as antigas)
        api.post(
            "/auth/login",
            json={"email": f"x{index}@example.com", "password": "y" * 20},
            headers=WEB,
        )
    use_session(api, token)

    assert delete_account(api) == 429


# --- apagar conta -----------------------------------------------------------------------


def test_delete_account_removes_everything_and_ends_the_session(
    api: TestClient, engine: Engine, note_pdf: Callable[..., bytes]
) -> None:
    other_device = sign_up(api, "ana@example.com")
    sign_in(api, "ana@example.com")
    import_csv(api)
    add_everything_else(api)
    # Troca de código e linha de arquivo excluída: também saem com a conta.
    alias = {"old": "ZZZZ3", "new": "YYYY3"}
    assert api.put("/assets/aliases", json=alias, headers=WEB).status_code == 200
    imported = api.get("/trades", headers=WEB).json()[0]
    assert api.delete(f"/trades/{imported['id']}", headers=WEB).status_code == 204
    # Finanças (ADR 0014): conta, lançamento e categorias padrão saem com a conta.
    conta = {"name": "Conta", "institution": "inter", "opening_date": "2026-11-01"}
    finance_account = api.post("/finance/accounts", json=conta, headers=WEB).json()["id"]
    entry = {
        "account_id": finance_account,
        "posted_on": "2026-11-02",
        "amount": "-1.00",
        "description": "Café",
        "category_id": api.get("/finance/categories", headers=WEB).json()[0]["id"],
    }
    created = api.post("/finance/transactions", json=entry, headers=WEB).json()["id"]
    rule = {"transaction_id": created, "category_id": entry["category_id"]}
    assert api.post("/finance/rules", json=rule, headers=WEB).status_code == 201
    orcamento = {"amount": "100.00", "month": None}
    budget_url = f"/finance/budgets/{entry['category_id']}"
    assert api.put(budget_url, json=orcamento, headers=WEB).status_code == 204
    grupo = {"name": "Casa", "percent": "30", "category_ids": [entry["category_id"]]}
    assert api.post("/finance/budget-groups", json=grupo, headers=WEB).status_code == 201
    previsao = {
        "name": "IPVA",
        "category_id": entry["category_id"],
        "amount": "900.00",
        "start": "2027-01",
        "every_months": 12,
    }
    assert api.post("/finance/forecasts", json=previsao, headers=WEB).status_code == 201
    recorrente = {
        "description": "Aluguel",
        "account_id": finance_account,
        "category_id": entry["category_id"],
        "amount": "-1500.00",
        "day": 5,
        "every_months": 1,
        "start": "2026-11",
    }
    model = api.post("/finance/recurring", json=recorrente, headers=WEB).json()["id"]
    post = {"month": "2026-11"}
    assert api.post(f"/finance/recurring/{model}/post", json=post, headers=WEB).status_code == 201
    assert api.put("/goals/net_worth", json={"target": "1000.00"}, headers=WEB).status_code == 204
    objective = {"name": "Viagem", "target": "500.00", "account_id": finance_account}
    assert api.post("/objectives", json=objective, headers=WEB).status_code == 201
    statement = (
        b"<OFX><STMTRS><CURDEF>BRL<BANKTRANLIST><STMTTRN><DTPOSTED>20261103"
        b"<TRNAMT>-2,00<FITID>F1<MEMO>Padaria</STMTTRN></BANKTRANLIST></STMTRS></OFX>"
    )
    imported = api.post(
        "/finance/imports",
        data={"account_id": finance_account},
        files={"file": ("x.ofx", statement, "application/octet-stream")},
        headers=WEB,
    )
    assert imported.status_code == 201, imported.text
    lent = {"file": ("aluguel.pdf", note_pdf([LENDING_NOTE]), "application/pdf")}
    assert api.post("/imports/lending-notes", files=lent, headers=WEB).json()["saved"] == 2

    assert delete_account(api) == 204

    assert api.get("/auth/me").status_code == 401
    use_session(api, other_device)
    assert api.get("/auth/me").status_code == 401
    login = api.post(
        "/auth/login", json={"email": "ana@example.com", "password": PASSWORD}, headers=WEB
    )
    assert login.status_code == 401
    with engine.connect() as connection:
        for table in (
            "users",
            "sessions",
            "imports",
            "trades",
            "income_events",
            "user_asset_classes",
            "allocation_targets",
            "audit_events",
            "corporate_events",
            "holdings",
            "holding_entries",
            "subscription_rights",
            "loan_exits",
            "reserve_goals",
            "user_asset_settings",
            "watchlist_items",
            "notice_marks",
            "price_alerts",
            "basket_prices",
            "tax_opening_losses",
            "portfolios",
            "darf_payments",
            "user_asset_profiles",
            "income_auto_dismissals",
            "issue_confirmations",
            "income_announcements",
            "jcp_approvals",
            "ticker_aliases",
            "import_exclusions",
            "brokerage_notes",
            "brokerage_note_fees",
            "finance_accounts",
            "finance_categories",
            "finance_transactions",
            "finance_imports",
            "finance_rules",
            "finance_budgets",
            "finance_budget_groups",
            "finance_budget_group_members",
            "finance_forecasts",
            "finance_recurring",
            "finance_recurring_months",
            "financial_goals",
            "objectives",
            "lending_settlements",
        ):
            assert connection.scalar(text(f"SELECT count(*) FROM {table}")) == 0  # noqa: S608


def test_delete_account_clears_the_cookie(api: TestClient) -> None:
    sign_up(api, "ana@example.com")

    response = api.post(
        "/account/delete", json={"password": PASSWORD, "confirmation": "APAGAR"}, headers=WEB
    )

    assert response.status_code == 204
    assert f'{COOKIE}=""' in response.headers["set-cookie"]


def test_delete_account_keeps_other_users_data(api: TestClient) -> None:
    bia = sign_up(api, "bia@example.com")
    import_csv(api)
    sign_up(api, "ana@example.com")

    assert delete_account(api) == 204

    use_session(api, bia)
    assert api.get("/auth/me").json() == {
        "email": "bia@example.com",
        "two_factor": False,
        "two_factor_setup_required": False,
        "admin": False,
    }
    assert len(api.get("/imports").json()) == 1


def test_delete_account_requires_the_right_password(api: TestClient) -> None:
    sign_up(api, "ana@example.com")

    assert delete_account(api, password="senha errada demais") == 403
    assert api.get("/auth/me").status_code == 200


@pytest.mark.parametrize("confirmation", ["", "apagar", "SIM", "APAGAR "])
def test_delete_account_requires_typing_the_confirmation(
    api: TestClient, confirmation: str
) -> None:
    sign_up(api, "ana@example.com")

    assert delete_account(api, confirmation=confirmation) == 422
    assert api.get("/auth/me").status_code == 200


def test_delete_account_limits_password_guesses(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    for _ in range(5):
        assert delete_account(api, password="senha errada demais") == 403

    assert delete_account(api) == 429
    assert api.get("/auth/me").status_code == 200


# --- proteção comum ---------------------------------------------------------------------

ROUTES = [
    ("post", "/account/export"),
    ("get", "/account/activity"),
    ("post", "/account/sessions/revoke-others"),
    ("get", "/account/sessions"),
    ("post", "/account/sessions/00000000-0000-0000-0000-000000000000/revoke"),
    ("post", "/account/delete"),
]


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_account_routes_require_login(api: TestClient, method: str, path: str) -> None:
    response = api.request(
        method, path, json={"password": PASSWORD, "confirmation": "APAGAR"}, headers=WEB
    )

    assert response.status_code == 401


@pytest.mark.parametrize(("method", "path"), ROUTES)
def test_account_routes_require_the_web_client_header(
    api: TestClient, method: str, path: str
) -> None:
    sign_up(api, "ana@example.com")

    response = api.request(method, path, json={"password": PASSWORD, "confirmation": "APAGAR"})

    assert response.status_code == 403
    assert api.get("/auth/me").status_code == 200


def add_everything_else(api: TestClient) -> None:
    """Provento, classe escolhida e meta: o que a exportação e a exclusão têm de cobrir."""
    income = {"pay_date": "2026-02-10", "ticker": "ITSA4", "kind": "dividendo", "amount": "3.21"}
    assert api.post("/income", json=income, headers=WEB).status_code == 201
    assert api.put("/assets/ITSA4", json={"asset_class": "outros"}, headers=WEB).status_code == 200
    targets = {"currency": "BRL", "targets": {"outros": "100"}}
    assert api.put("/allocation/targets", json=targets, headers=WEB).status_code == 204
    ceiling = api.put("/assets/ITSA4/ceiling", json={"price": "14.5"}, headers=WEB)
    assert ceiling.status_code == 200
    tickers = {"currency": "BRL", "asset_class": "outros", "targets": {"ITSA4": "100"}}
    assert api.put("/allocation/tickers", json=tickers, headers=WEB).status_code == 204
    watch = {"currency": "BRL", "ceiling_price": "40", "note": "comprar em breve"}
    assert api.put("/watchlist/WEGE3", json=watch, headers=WEB).status_code == 200
    losses = {"comum": "100", "fii": "0"}
    assert api.put("/tax/opening-losses", json=losses, headers=WEB).status_code == 200
    # Pagamento de DARF (o mês e a data já passaram; a validação usa a data de hoje real).
    darf = {"paid_on": "2026-02-15", "principal": "10.00"}
    assert api.put("/tax/darf/2026-01", json=darf, headers=WEB).status_code == 200
    # Cadastro do ativo (setor, segmento, gestora): por pessoa, sai com a conta.
    profile = {"manager": "Itaúsa"}
    assert api.put("/assets/ITSA4/profile", json=profile, headers=WEB).status_code == 200


def test_export_includes_income_classes_targets_and_activity(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    import_csv(api)
    add_everything_else(api)

    body = api.post("/account/export", json={"password": PASSWORD}, headers=WEB).json()

    assert [(e["ticker"], e["amount"]) for e in body["income_events"]] == [("ITSA4", "3.21")]
    assert body["asset_classes"] == [
        {"ticker": "ITSA4", "asset_class": "outros", "custom_class_id": None}
    ]
    main = next(p["id"] for p in body["portfolios"] if p["is_main"])
    assert body["allocation_targets"] == [
        {"portfolio_id": main, "currency": "BRL", "asset_class": "outros", "target_pct": "100.00"}
    ]
    assert body["asset_settings"] == [
        {
            "portfolio_id": main,
            "ticker": "ITSA4",
            "currency": "BRL",
            "ceiling_price": "14.5",
            "target_class": "outros",
            "target_custom_class_id": None,
            "target_pct": "100.00",
        }
    ]
    assert {item["action"] for item in body["activity"]} >= {
        "import.created",
        "income.created",
        "asset.class_changed",
        "targets.updated",
        "asset.ceiling_set",
        "targets.tickers_updated",
    }
    assert (
        "dedupe" not in api.post("/account/export", json={"password": PASSWORD}, headers=WEB).text
    )


def test_activity_is_only_the_signed_in_users(api: TestClient) -> None:
    sign_up(api, "ana@example.com")
    import_csv(api)
    sign_up(api, "bia@example.com")

    activity = api.get("/account/activity", headers=WEB).json()

    assert activity == []
