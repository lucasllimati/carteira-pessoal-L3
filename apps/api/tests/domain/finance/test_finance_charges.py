"""Cobranças para conferir (B4): ficou mais caro, veio repetida, tarifas e IOF do ano."""

import uuid
from decimal import Decimal

import pytest

from carteira.domain.calendar import YearMonth
from carteira.domain.finance.charges import price_rises, repeated_charges, year_fees
from carteira.domain.finance.suggestions import Seen

BANK = uuid.UUID(int=1)
CARD = uuid.UUID(int=2)
FUN = uuid.UUID(int=3)
TODAY = YearMonth(2026, 12)


def seen(month: str, amount: str, text: str = "STREAMING", day: int = 5, account=BANK) -> Seen:
    year, number = map(int, month.split("-"))
    return Seen(text, account, YearMonth(year, number), Decimal(amount), FUN, False, day)


def monthly(*amounts: str, text: str = "STREAMING") -> list[Seen]:
    """Uma cobrança por mês, a última em dezembro."""
    first = TODAY.shift(1 - len(amounts))
    return [seen(str(first.shift(i)), a, text) for i, a in enumerate(amounts)]


def test_a_steady_subscription_that_went_up_is_reported():
    [rise] = price_rises(monthly("-39.90", "-39.90", "-39.90", "-44.90"), TODAY)

    assert (rise.pattern, rise.usual, rise.amount) == (
        "STREAMING",
        Decimal("39.90"),
        Decimal("44.90"),
    )
    assert (rise.month, rise.every, rise.category_id) == (TODAY, 1, FUN)


@pytest.mark.parametrize(
    "amounts",
    [
        ("-39.90", "-39.90", "-39.90", "-39.90"),  # igual
        ("-100.00", "-100.00", "-100.00", "-104.99"),  # menos de 5%
        ("-10.00", "-10.00", "-10.00", "-10.99"),  # menos de 1 real
        ("-39.90", "-39.90", "-39.90", "-29.90"),  # baixou
        ("-80.00", "-130.00", "-95.00", "-150.00"),  # conta que sempre varia
        ("-39.90", "-39.90", "-44.90"),  # pouco histórico
        ("-39.90", "-39.90", "-39.90", "-44.90", "-44.90"),  # subiu no mês passado: já avisou
    ],
)
def test_what_is_not_a_price_rise(amounts):
    assert price_rises(monthly(*amounts), TODAY) == []


def test_exactly_five_percent_counts():
    assert len(price_rises(monthly("-100.00", "-100.00", "-100.00", "-105.00"), TODAY)) == 1


def test_a_yearly_charge_compares_with_last_year():
    [rise] = price_rises([seen("2025-11", "-200.00"), seen("2026-11", "-260.00")], TODAY)

    assert (rise.every, rise.usual, rise.amount) == (12, Decimal("200.00"), Decimal("260.00"))


def test_a_cancelled_subscription_is_not_reported():
    old = [
        seen(m, a)
        for m, a in zip(
            ("2026-06", "2026-07", "2026-08", "2026-09"),
            ("-39.90", "-39.90", "-39.90", "-49.90"),
            strict=True,
        )
    ]

    assert price_rises(old, TODAY) == []


def test_two_charges_in_the_month_are_a_repeat_and_not_a_rise():
    entries = [*monthly("-39.90", "-39.90", "-39.90", "-39.90"), seen("2026-12", "-39.90", day=9)]

    assert price_rises(entries, TODAY) == []
    [again] = repeated_charges(entries, TODAY)
    assert (again.pattern, again.amount, again.count) == ("STREAMING", Decimal("39.90"), 2)
    assert (again.month, again.days) == (TODAY, [5, 9])


def test_a_refund_cancels_the_repeat():
    entries = [*monthly("-39.90", "-39.90", "-39.90"), seen("2026-12", "-39.90", day=9)]

    assert repeated_charges([*entries, seen("2026-12", "39.90", day=12)], TODAY) == []


def test_a_rise_refunded_in_full_is_not_reported():
    entries = [*monthly("-39.90", "-39.90", "-39.90", "-44.90"), seen("2026-12", "44.90", day=9)]

    assert price_rises(entries, TODAY) == []


def test_a_refund_among_three_charges_is_told_apart_from_the_days():
    entries = [
        *monthly("-39.90", "-39.90", "-39.90"),
        seen("2026-12", "-39.90", day=9),
        seen("2026-12", "-39.90", day=12),
        seen("2026-12", "39.90", day=13),
    ]

    [item] = repeated_charges(entries, TODAY)
    assert (item.count, item.refunded, item.days) == (2, 1, [5, 9, 12])


def test_what_usually_comes_more_than_once_is_not_a_repeat():
    entries = [
        seen(m, "-5.00", "ONIBUS", day) for m in ("2026-10", "2026-11", "2026-12") for day in (3, 4)
    ]

    assert repeated_charges(entries, TODAY) == []


def test_different_amounts_in_the_month_are_not_a_repeat():
    entries = [*monthly("-39.90", "-39.90", "-39.90"), seen("2026-12", "-12.00", day=9)]

    assert repeated_charges(entries, TODAY) == []


def test_last_months_repeat_still_shows_but_older_ones_do_not():
    base = [seen(f"2026-{m:02d}", "-39.90") for m in range(7, 13)]

    assert [
        r.month for r in repeated_charges([*base, seen("2026-11", "-39.90", day=9)], TODAY)
    ] == [YearMonth(2026, 11)]
    assert repeated_charges([*base, seen("2026-10", "-39.90", day=9)], TODAY) == []


def test_the_same_charge_on_two_accounts_is_a_repeat():
    entries = [*monthly("-39.90", "-39.90", "-39.90"), seen("2026-12", "-39.90", account=CARD)]

    assert repeated_charges(entries, TODAY)[0].days == [5, 5]


def test_year_fees_split_bank_fees_from_iof_and_net_refunds():
    fees = year_fees(
        [
            seen("2026-01", "-30.00", "TARIFA PACOTE DE SERVICOS"),
            seen("2026-02", "-10.00", "TAR. TED"),
            seen("2026-03", "10.00", "ESTORNO TARIFA TED"),
            seen("2026-04", "-25.00", "ANUIDADE DIFERENCIADA 03/12"),
            seen("2026-05", "-3.50", "IOF COMPRA INTERNACIONAL"),
            seen("2025-12", "-99.00", "TARIFA PACOTE DE SERVICOS"),  # outro ano
        ],
        2026,
    )

    assert (fees.fees, fees.iof, fees.count) == (Decimal("55.00"), Decimal("3.50"), 5)


@pytest.mark.parametrize(
    "text", ["CESTA BASICA", "ANUIDADE CONSELHO", "TARGET LOJA", "BIOFARMA", "STARBUCKS"]
)
def test_words_that_only_look_like_fees_are_left_out(text):
    assert year_fees([seen("2026-05", "-50.00", text)], 2026).count == 0


def test_year_fees_add_up_interest_and_name_what_weighed_most():
    fees = year_fees(
        [
            seen("2026-01", "-80.00", "JUROS DE MORA FATURA"),
            seen("2026-02", "-120.00", "ENCARGOS ROTATIVO"),
            seen("2026-02", "20.00", "ESTORNO JUROS"),
            seen("2026-03", "50.00", "JUROS SOBRE CAPITAL PROPRIO"),
            seen("2026-03", "9.00", "CREDITO JUROS POUPANCA"),  # recebido, não pago
            seen("2026-04", "-300.00", "LOJA 3X SEM JUROS"),
            seen("2026-05", "-30.00", "TARIFA PACOTE DE SERVICOS"),
        ],
        2026,
    )

    assert (fees.interest, fees.fees, fees.count) == (Decimal("180.00"), Decimal("30.00"), 4)
    assert [amount for _, amount in fees.top] == [
        Decimal("120.00"),
        Decimal("80.00"),
        Decimal("30.00"),
    ]
