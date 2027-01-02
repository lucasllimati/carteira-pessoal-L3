"""Avisos no celular: ligar, conferir uma vez por dia, não repetir e não vazar valores."""

from collections.abc import Iterator, Mapping
from datetime import UTC, date, datetime, timedelta, tzinfo
from decimal import Decimal
from fractions import Fraction
from uuid import UUID

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.models import PhoneNoticeRow, PurchaseReasonRow, SessionRow
from carteira.adapters.persistence.phones import PhoneRepository
from carteira.adapters.persistence.repositories import UserRepository
from carteira.adapters.push import Delivery
from carteira.api.routes import phone_notices as routes
from carteira.api.routes.phone_notices import get_push_sender
from carteira.application import phone_notices as cases
from carteira.application.event_search import Feeds
from carteira.core.crypto import Keys
from carteira.domain.income_auto import AnnouncementFetch
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.company_report import CompanyReport
from carteira.domain.portfolio.event_prices import SubscriptionOffer
from carteira.domain.portfolio.fund_report import FundReport

WEB = {"x-carteira-client": "web"}
PHONE = "https://fcm.googleapis.com/fcm/send/phone"
LAPTOP = "https://updates.push.services.mozilla.com/wpush/v2/laptop"
KEYS = Keys(master="a2tra2tra2tra2tra2tra2tra2tra2tra2tra2tra2s=", hashing="")
MORNING = datetime(2026, 12, 28, 9, 30, tzinfo=UTC)


class DayBefore(datetime):
    """O relógio da rota: liga o aparelho na véspera de `MORNING`, seja qual for o dia real."""

    @classmethod
    def now(cls, tz: tzinfo | None = None) -> "DayBefore":
        return cls.fromtimestamp((MORNING - timedelta(days=1)).timestamp(), tz)


class FakePush:
    def __init__(self) -> None:
        self.sent: list[str] = []
        self.answers: dict[str, Delivery] = {}

    def send(self, endpoint: str) -> Delivery:
        self.sent.append(endpoint)
        return self.answers.get(endpoint, Delivery.SENT)


class FakeMarket:
    """Cotações e balanços: HGLG11 a 95 com cota patrimonial de 100, PETR4 a 30 contra 25."""

    def __init__(self) -> None:
        self.asked: list[str] = []
        self.as_of = MORNING

    def get_quotes(self, tickers: Mapping[str, Currency]) -> dict[str, Quote]:
        self.asked += tickers
        prices = {"HGLG11": "95", "PETR4": "30"}
        return {
            code: Quote(code, Money(Decimal(prices[code]), Currency.BRL), None, self.as_of)
            for code in tickers
            if code in prices
        }


class Funds:
    def reports(self) -> Mapping[str, FundReport]:
        return {"HGLG": FundReport(date(2026, 11, 1), Decimal(100), None, None)}


class Companies:
    def reports(self) -> Mapping[str, CompanyReport]:
        return {"PETR": CompanyReport(date(2026, 9, 30), Decimal(25), None)}


@pytest.fixture
def push(api: TestClient, monkeypatch: pytest.MonkeyPatch) -> Iterator[FakePush]:
    monkeypatch.setattr(routes, "datetime", DayBefore)
    fake = FakePush()
    app = api.app
    assert isinstance(app, FastAPI)
    app.dependency_overrides[get_push_sender] = lambda: fake
    yield fake
    del app.dependency_overrides[get_push_sender]


def sign_up(api: TestClient, email: str = "ana@example.com") -> None:
    body = {"email": email, "password": "uma-senha-bem-longa"}
    assert api.post("/auth/register", json=body, headers=WEB).status_code == 201


def turn_on(api: TestClient, endpoint: str = PHONE, *, prices: bool = False) -> bool:
    body = {"endpoint": endpoint, "prices": prices}
    response = api.put("/phone-notices/device", json=body, headers=WEB)
    assert response.status_code == 200, response.text
    delivered: bool = response.json()["delivered"]
    return delivered


def devices(api: TestClient) -> list[dict[str, str]]:
    found: list[dict[str, str]] = api.get("/phone-notices", headers=WEB).json()["devices"]
    return found


def check(
    factory: sessionmaker[Session],
    push: FakePush,
    now: datetime = MORNING,
    market: FakeMarket | None = None,
) -> int:
    prices = cases.Prices(market or FakeMarket(), Funds(), Companies())
    return cases.run(factory, push, prices, KEYS, now)


def titles(factory: sessionmaker[Session], now: datetime = MORNING) -> list[str]:
    with factory() as session:
        user = UserRepository(session).get_by_email("ana@example.com")
        assert user is not None
        rows = PhoneRepository(session).latest(user.id, now - timedelta(hours=1))
        return [row.title for row in rows]


def card_with_bill(api: TestClient, *, due_day: int, amount: str = "-250.00") -> None:
    card = {
        "name": "Nubank",
        "institution": "nubank",
        "kind": "credit_card",
        "opening_balance": "0.00",
        "opening_date": "2026-10-01",
        "closing_day": 20,
        "due_day": due_day,
    }
    created = api.post("/finance/accounts", json=card, headers=WEB)
    assert created.status_code == 201, created.text
    spent = {
        "account_id": created.json()["id"],
        "posted_on": "2026-12-10",
        "amount": amount,
        "description": "Mercado",
    }
    assert api.post("/finance/transactions", json=spent, headers=WEB).status_code == 201


def test_turning_on_sends_a_test_and_lists_the_device(api: TestClient, push: FakePush) -> None:
    sign_up(api)

    assert turn_on(api)
    assert turn_on(api, prices=True)  # de novo só muda a escolha

    found = devices(api)
    assert [(d["prices"], len(d["fingerprint"])) for d in found] == [(True, 64)]
    assert PHONE not in api.get("/phone-notices", headers=WEB).text
    latest = api.get("/phone-notices/latest", headers=WEB).json()
    assert latest == [{"title": "Avisos ligados neste aparelho", "url": "/conta"}]


def test_an_address_outside_the_list_is_refused(api: TestClient, push: FakePush) -> None:
    sign_up(api)
    body = {"endpoint": "https://127.0.0.1/admin", "prices": False}
    assert api.put("/phone-notices/device", json=body, headers=WEB).status_code == 422
    assert push.sent == []


def test_there_is_a_limit_of_devices(api: TestClient, push: FakePush) -> None:
    sign_up(api)
    for index in range(cases.MAX_DEVICES):
        turn_on(api, f"{PHONE}{index}")
    body = {"endpoint": PHONE, "prices": False}
    assert api.put("/phone-notices/device", json=body, headers=WEB).status_code == 422
    turn_on(api, f"{PHONE}0")  # quem já está na lista continua podendo mudar


def test_another_person_does_not_see_nor_turn_off_my_device(
    api: TestClient, push: FakePush
) -> None:
    sign_up(api)
    turn_on(api)
    mine = devices(api)[0]["id"]

    sign_up(api, "bia@example.com")

    assert devices(api) == []
    assert api.get("/phone-notices/latest", headers=WEB).json() == []
    assert api.delete(f"/phone-notices/device/{mine}", headers=WEB).status_code == 404
    turn_on(api)  # o mesmo navegador passa para a conta nova
    api.post("/auth/logout", headers=WEB)
    login = {"email": "ana@example.com", "password": "uma-senha-bem-longa"}
    assert api.post("/auth/login", json=login, headers=WEB).status_code == 200
    assert devices(api) == []


def test_a_bill_about_to_expire_is_told_once_without_the_amount(
    api: TestClient, push: FakePush, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    card_with_bill(api, due_day=30)
    turn_on(api)
    turn_on(api, LAPTOP)
    push.sent.clear()

    assert check(session_factory, push) == 2
    assert sorted(push.sent) == sorted([PHONE, LAPTOP])
    assert titles(session_factory) == ["Fatura Nubank vence em 2 dias"]

    assert check(session_factory, push, MORNING + timedelta(hours=2)) == 0  # já viu hoje
    assert check(session_factory, push, MORNING + timedelta(days=1)) == 0  # já avisou
    due_day = MORNING + timedelta(days=2)
    assert check(session_factory, push, due_day) == 2
    assert titles(session_factory, due_day) == ["Fatura Nubank vence hoje"]
    late = MORNING + timedelta(days=3)
    assert check(session_factory, push, late) == 2
    assert titles(session_factory, late) == ["Fatura Nubank venceu em 30/12"]


def test_a_darf_about_to_expire_is_told(
    api: TestClient, push: FakePush, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    for side, day, price in (("buy", "2026-10-05", "10"), ("sell", "2026-11-10", "30")):
        trade = {
            "ticker": "PETR4",
            "side": side,
            "quantity": "1000",
            "unit_price": price,
            "trade_date": day,
            "fees": "0",
            "currency": "BRL",
        }
        assert api.post("/trades", json=trade, headers=WEB).status_code == 201
    turn_on(api)

    assert check(session_factory, push) == 1
    [title] = titles(session_factory)
    assert title.startswith("DARF de 11/2026 vence")


def test_nothing_before_nine_nor_without_something_to_say(
    api: TestClient, push: FakePush, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    turn_on(api)
    push.sent.clear()

    assert check(session_factory, push, MORNING.replace(hour=8)) == 0
    assert check(session_factory, push) == 0
    assert push.sent == []


def test_when_no_device_got_it_tries_again_tomorrow_and_drops_the_dead_one(
    api: TestClient, push: FakePush, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    card_with_bill(api, due_day=31)
    turn_on(api)
    turn_on(api, LAPTOP)
    push.answers = {PHONE: Delivery.FAILED, LAPTOP: Delivery.GONE}

    assert check(session_factory, push) == 0
    assert len(devices(api)) == 1

    push.answers = {}
    assert check(session_factory, push, MORNING + timedelta(days=1)) == 1


def watch(api: TestClient, ticker: str, ceiling: str | None, book: str | None) -> None:
    body = {"currency": "BRL", "ceiling_price": ceiling, "max_price_to_book": book, "note": None}
    assert api.put(f"/watchlist/{ticker}", json=body, headers=WEB).status_code == 200


def test_prices_only_leave_for_who_asked(
    api: TestClient, push: FakePush, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    watch(api, "HGLG11", "96", "0.95")
    watch(api, "PETR4", None, "1.19")  # 30 / 25 = 1,20: ainda acima
    watch(api, "VALE3", None, None)  # sem limite, nem pergunta a cotação
    turn_on(api)
    market = FakeMarket()

    assert check(session_factory, push, market=market) == 0
    assert market.asked == []

    turn_on(api, prices=True)
    tomorrow = MORNING + timedelta(days=1)
    assert check(session_factory, push, tomorrow, market) == 1
    assert sorted(market.asked) == ["HGLG11", "PETR4"]
    assert titles(session_factory, tomorrow) == [
        "HGLG11 chegou ao preço teto e ao P/VP que você definiu"
    ]
    assert check(session_factory, push, tomorrow + timedelta(days=1), market) == 0


def test_a_price_alert_rings_once_and_only_for_who_asked(
    api: TestClient, push: FakePush, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    for direction, price in (("down", "30"), ("down", "20")):
        body = {"ticker": "PETR4", "currency": "BRL", "direction": direction, "price": price}
        assert api.post("/portfolio/price-alerts", json=body, headers=WEB).status_code == 204
    turn_on(api)
    market = FakeMarket()
    assert check(session_factory, push, market=market) == 0
    assert market.asked == []

    turn_on(api, prices=True)
    tomorrow = MORNING + timedelta(days=1)
    assert check(session_factory, push, tomorrow, market) == 1
    assert titles(session_factory, tomorrow) == ["PETR4 chegou ao preço do seu alerta"]
    assert check(session_factory, push, tomorrow + timedelta(days=1), market) == 0


def test_an_old_quote_says_nothing(
    api: TestClient, push: FakePush, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    watch(api, "HGLG11", "96", None)
    turn_on(api, prices=True)
    market = FakeMarket()
    market.as_of = MORNING - timedelta(days=8)

    assert check(session_factory, push, market=market) == 0


def test_the_trouble_of_one_person_does_not_silence_the_other(
    api: TestClient,
    push: FakePush,
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    sign_up(api, "bia@example.com")
    turn_on(api, LAPTOP)
    with session_factory() as session:
        bia = UserRepository(session).get_by_email("bia@example.com")
        assert bia is not None
        broken = bia.id
    sign_up(api)
    card_with_bill(api, due_day=30)
    turn_on(api)
    real = cases.due_notices

    def due(
        session: Session, keys: Keys, user_id: UUID, today: date, _: object
    ) -> list[cases.Notice]:
        if user_id == broken:
            raise RuntimeError
        return real(session, keys, user_id, today)

    monkeypatch.setattr(cases, "due_notices", due)

    assert check(session_factory, push) == 1


def test_reading_the_notice_does_not_keep_a_forgotten_session_alive(
    api: TestClient, push: FakePush, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    old = datetime.now(UTC) - timedelta(days=2)
    with session_factory.begin() as session:
        session.execute(update(SessionRow).values(last_seen_at=old))

    def seen() -> datetime | None:
        with session_factory() as session:
            return session.scalar(select(SessionRow.last_seen_at))

    assert api.get("/phone-notices/latest", headers=WEB).status_code == 200
    assert seen() == old
    assert api.get("/phone-notices", headers=WEB).status_code == 200
    assert seen() != old


def test_the_export_tells_the_device_but_not_its_address(api: TestClient, push: FakePush) -> None:
    sign_up(api)
    turn_on(api, prices=True)
    body = {"password": "uma-senha-bem-longa"}
    exported = api.post("/account/export", json=body, headers=WEB)
    assert exported.status_code == 200, exported.text
    assert exported.json()["phone_devices"][0]["prices"] is True
    assert exported.json()["phone_notice_details"] is False
    assert PHONE not in exported.text


def test_the_month_and_the_backup_are_told_once(
    api: TestClient, push: FakePush, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    turn_on(api)
    first = datetime(2027, 1, 1, 10, tzinfo=UTC)
    prices = cases.Prices(FakeMarket(), Funds(), Companies())
    late = cases.backup_notice(first - timedelta(days=8), first)

    assert cases.run(session_factory, push, prices, KEYS, first, backup=late) == 1
    assert titles(session_factory, first) == [
        "O backup da Carteira está atrasado",
        "O fechamento de dezembro está pronto",
    ]
    second = first + timedelta(days=1)
    assert cases.run(session_factory, push, prices, KEYS, second, backup=late) == 0


def test_a_recent_backup_or_the_middle_of_the_month_say_nothing() -> None:
    assert cases.backup_notice(MORNING - timedelta(days=7), MORNING) is None
    assert cases.backup_notice(None, MORNING) is not None
    assert cases.month_notice(date(2027, 1, 6)) is None


def test_each_login_is_told_to_the_devices_of_that_person_only(
    api: TestClient, push: FakePush
) -> None:
    sign_up(api, "bia@example.com")
    turn_on(api, LAPTOP)
    sign_up(api)
    turn_on(api)
    push.sent.clear()
    chrome = {**WEB, "user-agent": "Mozilla/5.0 (Windows NT 10.0) Chrome/140.0"}

    wrong = {"email": "ana@example.com", "password": "senha-errada-demais"}
    assert api.post("/auth/login", json=wrong, headers=chrome).status_code == 401
    assert push.sent == []
    login = {"email": "ana@example.com", "password": "uma-senha-bem-longa"}
    assert api.post("/auth/login", json=login, headers=chrome).status_code == 200

    assert push.sent == [PHONE]
    [latest] = api.get("/phone-notices/latest", headers=WEB).json()
    assert latest["title"].startswith("Entraram na sua conta pelo Chrome no Windows às ")


def test_a_broken_push_does_not_break_the_login(api: TestClient, push: FakePush) -> None:
    sign_up(api)
    turn_on(api)

    def broken(_endpoint: str) -> Delivery:
        raise RuntimeError

    push.send = broken  # type: ignore[method-assign]
    login = {"email": "ana@example.com", "password": "uma-senha-bem-longa"}
    assert api.post("/auth/login", json=login, headers=WEB).status_code == 200


def test_a_warranty_about_to_end_and_a_reason_to_reread(
    api: TestClient, push: FakePush, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    turn_on(api)
    warranty = {"name": "Geladeira", "bought_on": "2026-01-20", "ends_on": "2027-01-20"}
    assert api.post("/finance/warranties", json=warranty, headers=WEB).status_code == 201
    far = {**warranty, "name": "Fogão", "ends_on": "2028-01-20"}
    assert api.post("/finance/warranties", json=far, headers=WEB).status_code == 201
    trade = {
        "ticker": "ITSA4",
        "side": "buy",
        "quantity": "10",
        "unit_price": "10",
        "trade_date": "2026-01-15",
        "fees": "0",
        "currency": "BRL",
    }
    assert api.post("/trades", json=trade, headers=WEB).status_code == 201
    reason = {"ticker": "ITSA4", "bought_on": "2026-01-15", "reason": "Dividendos"}
    assert api.post("/purchase-reasons", json=reason, headers=WEB).status_code == 201
    with session_factory.begin() as session:
        session.execute(update(PurchaseReasonRow).values(reread_on=MORNING.date()))

    check(session_factory, push)

    assert {
        "A garantia de Geladeira acaba em 20/01",
        "Hora de reler por que você comprou ITSA4",
    } <= set(titles(session_factory))
    assert not any("Fogão" in title for title in titles(session_factory))
    assert check(session_factory, push, MORNING + timedelta(days=1)) == 0


def test_the_day_to_collect_never_says_who(
    api: TestClient, push: FakePush, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    turn_on(api)
    loan = {"who": "Bia", "amount": "50.00", "remind_on": MORNING.date().isoformat()}
    assert api.post("/finance/receivables", json=loan, headers=WEB).status_code == 201
    later = {**loan, "remind_on": (MORNING.date() + timedelta(days=9)).isoformat()}
    assert api.post("/finance/receivables", json=later, headers=WEB).status_code == 201

    check(session_factory, push)

    assert titles(session_factory).count("Lembrete: você tem dinheiro a receber para cobrar") == 1
    assert not any("Bia" in title for title in titles(session_factory))


def test_the_day_to_pay_someone_never_says_who(
    api: TestClient, push: FakePush, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    turn_on(api)
    debt = {"who": "Bia", "amount": "11.99", "remind_on": MORNING.date().isoformat()}
    later = {**debt, "remind_on": (MORNING.date() + timedelta(days=9)).isoformat()}
    for body in (debt, later, {**debt, "remind_on": None}):
        assert api.post("/finance/payables", json=body, headers=WEB).status_code == 201

    check(session_factory, push)

    assert titles(session_factory).count("Lembrete: você tem dinheiro a devolver para alguém") == 1
    assert not any("Bia" in title for title in titles(session_factory))


def test_the_reminder_comes_back_every_week_until_it_is_solved(
    api: TestClient, session_factory: sessionmaker[Session], push: FakePush
) -> None:
    sign_up(api)
    turn_on(api)
    first = MORNING.date() - timedelta(days=8)
    loan = {"who": "Bia", "amount": "50.00", "remind_on": first.isoformat()}
    created = api.post("/finance/receivables", json=loan, headers=WEB).json()["id"]
    sent = len(push.sent)
    check(session_factory, push)
    assert len(push.sent) == sent + 1
    with session_factory() as session:
        user = UserRepository(session).get_by_email("ana@example.com")
        assert user is not None
        keys = PhoneRepository(session).sent_keys(user.id)
    assert f"receivable:{first + timedelta(days=7)}" in keys

    fin = api.put(f"/finance/receivables/{created}/given-up", headers=WEB)
    assert fin.status_code == 204


def test_names_and_amounts_only_with_the_option_and_never_in_the_clear(
    api: TestClient, session_factory: sessionmaker[Session], push: FakePush
) -> None:
    sign_up(api)
    turn_on(api)
    assert api.get("/phone-notices", headers=WEB).json()["details"] is False
    on = api.put("/phone-notices/details", json={"details": True}, headers=WEB)
    assert on.status_code == 204
    loan = {"who": "Bia", "amount": "1050.00", "remind_on": MORNING.date().isoformat()}
    assert api.post("/finance/receivables", json=loan, headers=WEB).status_code == 201

    check(session_factory, push)

    assert not any("Bia" in title for title in titles(session_factory))
    with session_factory() as session:
        rows = session.execute(select(PhoneNoticeRow.key, PhoneNoticeRow.detail)).all()
    [sealed] = [row.detail for row in rows if row.key.startswith("receivable:")]
    assert sealed is not None
    assert b"Bia" not in sealed
    # Desligar apaga o que já estava escrito.
    off = api.put("/phone-notices/details", json={"details": False}, headers=WEB)
    assert off.status_code == 204
    with session_factory() as session:
        assert not any(session.scalars(select(PhoneNoticeRow.detail)).all())


def test_what_the_detail_says(api: TestClient, session_factory: sessionmaker[Session]) -> None:
    sign_up(api)
    api.put("/phone-notices/details", json={"details": True}, headers=WEB)
    day = MORNING.date()
    for who in ("Ana", "Bia", "Caio", "Davi"):
        loan = {"who": who, "amount": "1050.00", "remind_on": day.isoformat()}
        api.post("/finance/receivables", json=loan, headers=WEB)
    with session_factory() as session:
        user = UserRepository(session).get_by_email("ana@example.com")
        assert user is not None
        [notice] = [
            n
            for n in cases.due_notices(session, KEYS, user.id, day)
            if n.key.startswith("receivable:")
        ]
        assert notice.detail is not None
        fin = cases._finance(session, KEYS, user.id)
        text = fin.open(cases.DETAIL, notice.detail)
    assert text.startswith("Cobrar ")
    assert "R$ 1.050,00 (desde 28/12)" in text
    assert text.endswith(" e mais 1")


def test_it_warns_before_the_money_runs_out(
    api: TestClient, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    account = api.post(
        "/finance/accounts",
        json={
            "name": "Conta",
            "institution": "inter",
            "kind": "checking",
            "opening_balance": "100.00",
            "opening_date": "2026-12-01",
        },
        headers=WEB,
    ).json()["id"]
    day = MORNING.date() + timedelta(days=2)
    bill = {
        "account_id": account,
        "description": "Aluguel",
        "amount": "-150.00",
        "day": day.day,
        "every_months": 1,
        "start": f"{day:%Y-%m}",
        "end": None,
        "category_id": None,
    }
    created = api.post("/finance/recurring", json=bill, headers=WEB)
    assert created.status_code == 201, created.text

    def warned(today: date) -> list[str]:
        with session_factory() as session:
            user = UserRepository(session).get_by_email("ana@example.com")
            assert user is not None
            found = cases.due_notices(session, KEYS, user.id, today)
        return [n.title for n in found if n.key.startswith("cash:")]

    assert warned(MORNING.date()) == [f"Pode faltar dinheiro na conta em {day:%d/%m}"]
    assert warned(MORNING.date() - timedelta(days=10)) == []


class Dollar:
    def __init__(self, *rates: tuple[date, str]) -> None:
        self.rates = {day: Decimal(rate) for day, rate in rates}

    def usd_sell(self, start: date, end: date) -> dict[date, Decimal]:
        return {day: rate for day, rate in self.rates.items() if start <= day <= end}


def test_dollar_notice_goes_once_a_month_when_it_reaches_the_value(
    api: TestClient, push: FakePush, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    turn_on(api)
    assert (
        api.put("/phone-notices/dollar", json={"dollar_below": "5.10"}, headers=WEB).status_code
        == 204
    )
    assert api.get("/phone-notices", headers=WEB).json()["dollar_below"] == "5.1000"
    day = MORNING.date()

    def look(now: datetime, rate: str) -> None:
        dollar = Dollar((now.date() - timedelta(days=1), rate))
        prices = cases.Prices(FakeMarket(), Funds(), Companies(), dollar)
        cases.run(session_factory, push, prices, KEYS, now)

    look(MORNING, "5.1001")
    assert not [t for t in titles(session_factory) if "dólar" in t]
    look(MORNING + timedelta(days=1), "5.1000")
    look(MORNING + timedelta(days=2), "5.0000")
    found = [t for t in titles(session_factory) if "dólar" in t]
    assert found == [f"O dólar chegou ao valor que você marcou ({day:%d/%m})"]

    off = api.put("/phone-notices/dollar", json={"dollar_below": None}, headers=WEB)
    assert off.status_code == 204
    assert api.get("/phone-notices", headers=WEB).json()["dollar_below"] is None


class EventSources:
    def __init__(self, *, down: bool = False) -> None:
        self.down = down
        self.asked = 0

    def announcements(self, *, companies: object, funds: object) -> AnnouncementFetch:
        self.asked += 1
        if self.down:
            raise RuntimeError
        return AnnouncementFetch(
            offers=[
                SubscriptionOffer(
                    "PETR4", date(2026, 12, 1), Decimal(30), Decimal(10), date(2027, 1, 8)
                )
            ]
        )

    def splits(
        self, assets: Mapping[str, Currency]
    ) -> dict[str, list[tuple[date, Fraction]] | None]:
        return {ticker: [(date(2026, 6, 1), Fraction(2))] for ticker in assets}


@pytest.mark.parametrize(("prices", "asked"), [(True, 1), (False, 0)])
def test_events_to_confirm_are_told_only_to_who_let_the_codes_out(
    api: TestClient,
    push: FakePush,
    session_factory: sessionmaker[Session],
    prices: bool,
    asked: int,
) -> None:
    sign_up(api)
    trades = b"data;ticker;operacao;quantidade;preco;custos\n05/01/2026;PETR4;compra;50;30,00;0\n"
    api.post("/imports", files={"file": ("l.csv", trades, "text/csv")}, headers=WEB)
    turn_on(api, prices=prices)
    found = EventSources()
    feeds = Feeds(found, found)
    sources = cases.Prices(FakeMarket(), Funds(), Companies(), events=feeds)

    cases.run(session_factory, push, sources, KEYS, MORNING)

    assert found.asked == asked
    told = [t for t in titles(session_factory) if "evento" in t or "Subscrição" in t]
    assert sorted(told) == (
        [
            "Há evento da B3 para você confirmar na carteira",
            "Subscrição de PETR4 aberta até 08/01 na B3",
        ]
        if prices
        else []
    )


def test_a_source_that_breaks_does_not_silence_the_rest(
    api: TestClient, push: FakePush, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    card_with_bill(api, due_day=MORNING.day)
    trades = b"data;ticker;operacao;quantidade;preco;custos\n05/01/2026;PETR4;compra;50;30,00;0\n"
    api.post("/imports", files={"file": ("l.csv", trades, "text/csv")}, headers=WEB)
    turn_on(api, prices=True)
    down = EventSources(down=True)
    sources = cases.Prices(FakeMarket(), Funds(), Companies(), events=Feeds(down, down))

    cases.run(session_factory, push, sources, KEYS, MORNING)

    assert down.asked == 1
    assert any("Nubank" in title for title in titles(session_factory))


@pytest.mark.parametrize(
    ("imported", "today", "told"),
    [
        (datetime(2026, 12, 20, tzinfo=UTC), date(2027, 1, 4), True),
        (datetime(2027, 1, 2, tzinfo=UTC), date(2027, 1, 4), False),
        (datetime(2026, 12, 20, tzinfo=UTC), date(2027, 1, 11), False),
        (None, date(2027, 1, 4), False),
    ],
)
def test_the_statement_of_the_closed_month_is_asked_once(
    monkeypatch: pytest.MonkeyPatch, imported: datetime | None, today: date, told: bool
) -> None:
    monkeypatch.setattr(cases.LedgerRepository, "last_b3_import", lambda _self, _user: imported)
    found = cases._statement(None, UUID(int=1), today)  # type: ignore[arg-type]
    assert [n.key for n in found] == (["statement:2026-12"] if told else [])


def test_a_bill_that_did_not_come_is_told_once_and_without_its_name(
    api: TestClient, push: FakePush, session_factory: sessionmaker[Session]
) -> None:
    sign_up(api)
    turn_on(api)
    day = MORNING.date()
    account = api.post(
        "/finance/accounts",
        json={"name": "Conta", "institution": "inter", "opening_date": "2026-01-01"},
        headers=WEB,
    ).json()["id"]
    bill = {
        "description": "Academia Forte",
        "account_id": account,
        "amount": "-90.00",
        "day": (day - timedelta(days=5)).day,
        "every_months": 1,
        "start": f"{day - timedelta(days=5):%Y-%m}",
    }
    assert api.post("/finance/recurring", json=bill, headers=WEB).status_code == 201
    paid = {
        "account_id": account,
        "posted_on": (day - timedelta(days=1)).isoformat(),
        "amount": "-12.00",
        "description": "Padaria",
    }
    assert api.post("/finance/transactions", json=paid, headers=WEB).status_code == 201

    check(session_factory, push)
    assert titles(session_factory).count("Uma conta fixa não apareceu no extrato") == 1
    assert not any("Academia" in title for title in titles(session_factory))
    check(session_factory, push, MORNING + timedelta(days=1))
    assert titles(session_factory).count("Uma conta fixa não apareceu no extrato") == 1
