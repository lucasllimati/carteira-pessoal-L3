"""Eventos que faltam: fontes juntas, o que já está lançado e a quantidade a lançar."""

from datetime import date
from decimal import Decimal
from fractions import Fraction

from carteira.domain.ledger import (
    CorporateEvent,
    CorporateEventKind,
    LedgerEntry,
    Trade,
    TradeSide,
)
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.event_search import (
    PublicEvent,
    ex_after,
    from_ratio,
    ledger_currencies,
    merge,
    missing_events,
)

BRL, USD = Currency.BRL, Currency.USD
BONUS, SPLIT = CorporateEventKind.BONUS, CorporateEventKind.SPLIT
REVERSE = CorporateEventKind.REVERSE_SPLIT
TODAY = date(2026, 12, 24)


def buy(day: date, quantity: str, ticker: str = "ITSA4", currency: Currency = BRL) -> Trade:
    price = Money(Decimal(10), currency)
    return Trade(day, ticker, TradeSide.BUY, Decimal(quantity), price, Money.zero(currency))


def public(
    day: date, ratio: str, kind: CorporateEventKind = BONUS, *, sure: bool = False
) -> PublicEvent:
    return PublicEvent("ITSA4", day, Fraction(ratio), kind, sure)


def recorded(day: date, quantity: str, kind: CorporateEventKind = BONUS) -> CorporateEvent:
    return CorporateEvent(day, "ITSA4", kind, Decimal(quantity), BRL)


def search(entries: list[LedgerEntry], *events: PublicEvent) -> list[tuple[date, str, str, str]]:
    found = missing_events(entries, events, ledger_currencies(entries), today=TODAY)
    return [
        (
            m.event.ex_date,
            format(m.held, "f"),
            f"{m.quantity.normalize():f}",
            f"{m.exact.normalize():f}",
        )
        for m in found
    ]


BONUS_2024 = public(date(2024, 12, 3), "1.05")
BONUS_2025 = public(date(2025, 12, 19), "1.02")


def test_the_whole_shares_are_proposed_and_the_next_event_counts_with_them() -> None:
    assert search([buy(date(2023, 1, 2), "73")], BONUS_2025, BONUS_2024) == [
        (date(2024, 12, 3), "73", "3", "3.65"),
        (date(2025, 12, 19), "76", "1", "1.52"),
    ]


def test_an_event_already_in_the_ledger_is_not_proposed() -> None:
    """O extrato traz o dia do crédito, depois da data-ex; o tipo pode vir trocado."""
    base = buy(date(2023, 1, 2), "73")
    for entry in (
        recorded(date(2024, 12, 6), "3.65"),
        recorded(date(2024, 12, 2), "3"),
        recorded(date(2025, 1, 10), "3", SPLIT),
    ):
        assert search([base, entry], BONUS_2024) == []


def test_other_dates_directions_and_subscriptions_do_not_hide_it() -> None:
    base = buy(date(2023, 1, 2), "73")
    for entry in (
        recorded(date(2024, 11, 20), "3"),
        recorded(date(2025, 1, 20), "3"),
        recorded(date(2024, 12, 5), "3", CorporateEventKind.SUBSCRIPTION),
        recorded(date(2024, 12, 5), "60", REVERSE),
    ):
        assert len(search([base, entry], BONUS_2024)) == 1


def test_one_recorded_event_covers_one_announcement() -> None:
    twins = (public(date(2024, 12, 3), "1.1"), public(date(2024, 12, 20), "1.2"))
    found = search([buy(date(2023, 1, 2), "100"), recorded(date(2024, 12, 5), "10")], *twins)
    assert found == [(date(2024, 12, 20), "110", "22", "22")]


def test_no_position_too_small_or_in_the_future_is_left_out() -> None:
    assert search([buy(date(2024, 12, 3), "100")], BONUS_2024) == []  # comprou já ex
    assert search([buy(date(2023, 1, 2), "7")], BONUS_2024) == []  # 0,35 ação
    assert search([buy(date(2023, 1, 2), "100")], public(date(2027, 1, 4), "2", SPLIT)) == []


def test_splits_and_reverse_splits_follow_the_statement_quantities() -> None:
    base = [buy(date(2020, 1, 2), "105")]
    assert search(base, public(date(2024, 4, 16), "2", SPLIT))[0][2] == "105"  # recebidas
    assert search(base, public(date(2024, 5, 27), "1/10", REVERSE))[0][2:] == ("10", "10.5")
    # 1/3 exato: 9 vezes 4/3 dá 3 ações, não 2,999...
    assert search([buy(date(2020, 1, 2), "9")], public(date(2024, 5, 27), "4/3"))[0][2] == "3"


def test_in_dollars_the_fraction_stays() -> None:
    """A corretora de lá guarda fração de ação; a B3 leiloa a sobra."""
    base = [buy(date(2020, 1, 2), "1.25", currency=USD)]
    assert search(base, public(date(2024, 6, 10), "10", SPLIT)) == [
        (date(2024, 6, 10), "1.25", "11.25", "11.25")
    ]
    [(_, _, quantity, _)] = search(base, public(date(2024, 6, 10), "1/3", REVERSE))
    assert quantity == "0.4166666667"


def test_events_of_the_same_day_follow_the_ledger_order() -> None:
    """Grupamento, desdobro e bonificação, cada um sobre o que o anterior deixou."""
    day = date(2024, 5, 27)
    split, group = public(day, "50", SPLIT), public(day, "1/50", REVERSE)
    assert search([buy(date(2020, 1, 2), "120")], split, group) == [
        (day, "120", "2", "2.4"),
        (day, "2", "98", "98"),
    ]
    found = search([buy(date(2020, 1, 2), "100")], public(day, "1.1"), public(day, "2", SPLIT))
    assert [quantity for _, _, quantity, _ in found] == ["100", "20"]


def test_events_that_cancel_each_other_are_not_proposed() -> None:
    """50 viram 1 e 1 vira 50: quem tinha 100 segue com 100."""
    day = date(2024, 5, 27)
    pair = (public(day, "50", SPLIT), public(day, "1/50", REVERSE))
    assert search([buy(date(2020, 1, 2), "100")], *pair) == []
    # Com só um dos dois lançado, o outro falta de verdade.
    half = [buy(date(2020, 1, 2), "100"), recorded(date(2024, 5, 29), "2", REVERSE)]
    assert search(half, *pair) == [(day, "2", "98", "98")]


def test_the_kind_comes_from_the_ratio_when_only_the_history_has_it() -> None:
    def kind(ratio: str, currency: Currency = BRL) -> CorporateEventKind | None:
        event = from_ratio("ABCD3", date(2024, 1, 2), Fraction(ratio), currency)
        return None if event is None else event.kind

    assert [kind(r) for r in ("2", "1.05", "3/2", "1/8", "1", "0")] == [
        SPLIT,
        BONUS,
        BONUS,
        REVERSE,
        None,
        None,
    ]
    # Em dólar, fator quebrado costuma ser cisão: não vira proposta.
    assert [kind(r, USD) for r in ("4", "3/2", "1.046", "1/20")] == [
        SPLIT,
        SPLIT,
        None,
        REVERSE,
    ]


def test_the_official_kind_and_the_history_date_win() -> None:
    official = public(date(2025, 12, 19), "1.02", sure=True)
    history = public(date(2025, 12, 22), "1.02", SPLIT)
    [found] = merge([official], [history])
    assert (found.kind, found.sure, found.ex_date) == (BONUS, True, date(2025, 12, 22))
    assert len(merge([official], [BONUS_2024, public(date(2025, 12, 22), "1/2", REVERSE)])) == 3


def test_ex_date_is_the_next_weekday() -> None:
    assert ex_after(date(2025, 12, 18)) == date(2025, 12, 19)
    assert ex_after(date(2025, 12, 19)) == date(2025, 12, 22)
