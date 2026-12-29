"""O extrato da corretora: o que cada linha diz e com qual provento combina."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.finance.broker_credits import (
    BrokerCredit,
    CreditKind,
    labels,
    pair,
    read_credit,
)
from carteira.domain.finance.text import normalize
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import Currency, Money

FII, JCP = IncomeKind.FII_INCOME, IncomeKind.JCP


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (
            "Rendimentos de Clientes HGLG11 S/ 100",
            BrokerCredit(CreditKind.INCOME, "HGLG11", FII, Decimal(100)),
        ),
        (
            "Juros S/ Capital de Clientes ITSA4 S/ 1.200",
            BrokerCredit(CreditKind.INCOME, "ITSA4", JCP, Decimal(1200)),
        ),
        ("Dividendos ITSA4", BrokerCredit(CreditKind.INCOME, "ITSA4", IncomeKind.DIVIDEND)),
        (
            "Credito de Reembolso de Evento BRITSAACNPR7",
            BrokerCredit(CreditKind.REIMBURSEMENT, "ITSA4"),
        ),
        ("Crédito Ref. Taxa de Remuneração BTC ITSA", BrokerCredit(CreditKind.LENDING, "ITSA")),
        ("Operações em Bolsa Liq D+2 NC. 123", BrokerCredit(CreditKind.TRADES)),
        ("Ted Bco 001 - Recebimento de Ted - SPB", BrokerCredit(CreditKind.TRANSFER)),
        ("Pix recebido de Fulano", BrokerCredit(CreditKind.TRANSFER)),
        ("Rendimentos da conta", None),
        ("Salário", None),
    ],
)
def test_each_line_says_what_it_is(text: str, expected: BrokerCredit | None) -> None:
    assert read_credit(normalize(text), Decimal("10.00")) == expected


def test_a_reversal_is_left_to_the_person() -> None:
    assert read_credit(normalize("Rendimentos de Clientes HGLG11 S/ 100"), Decimal(-10)) is None


def test_every_kind_has_a_category() -> None:
    assert labels(BrokerCredit(CreditKind.INCOME, "HGLG11", FII)) == (
        "Rendimentos",
        "Rendimentos de FII",
    )
    for kind in CreditKind:
        income = FII if kind is CreditKind.INCOME else None
        assert all(labels(BrokerCredit(kind, "ITSA4", income)))


def event(day: int, amount: str, kind: IncomeKind = JCP, *, back: bool = False) -> IncomeEvent:
    money = Money(Decimal(amount), Currency.BRL)
    return IncomeEvent(date(2026, 12, day), "ITSA4", kind, money, reimbursement=back)


def test_the_pair_prefers_the_same_value_and_uses_each_income_once() -> None:
    received = [("a", event(7, "10")), ("b", event(7, "20")), ("c", event(7, "30"))]
    events = [event(6, "20"), event(7, "99"), event(7, "10", IncomeKind.DIVIDEND)]

    assert pair(received, events) == {"b": 0, "a": 1}


def test_a_reimbursement_only_pairs_with_a_reimbursement() -> None:
    received = [("a", event(7, "10", IncomeKind.OTHER, back=True))]

    assert pair(received, [event(7, "10")]) == {}
    assert pair(received, [event(7, "10", back=True)]) == {"a": 0}
