"""IOF e a compra no exterior: a faixa, o nome da loja e a dúvida."""

import uuid
from datetime import date
from decimal import Decimal

from carteira.domain.finance.foreign_tax import Charge, pair_taxes

ACCOUNT = uuid.UUID(int=1)


def charge(key: int, amount: str, text: str, day: int = 10, account: uuid.UUID = ACCOUNT) -> Charge:
    return Charge(uuid.UUID(int=key), account, date(2026, 11, day), Decimal(amount), text)


def pairs(*charges: Charge) -> dict[int, int]:
    return {tax.int: purchase.int for tax, purchase in pair_taxes(charges).items()}


def test_the_only_fitting_purchase_is_the_one() -> None:
    iof = charge(2, "-3.50", "IOF COMPRA INTERNACIONAL")
    assert pairs(iof, charge(3, "-100.00", "STEAM"), charge(4, "-900.00", "HOTEL")) == {2: 3}


def test_two_fitting_purchases_are_a_doubt_unless_the_store_is_named() -> None:
    both = (charge(3, "-100.00", "STEAM GAMES"), charge(4, "-100.00", "SPOTIFY"))
    assert pairs(charge(2, "-3.50", "IOF COMPRA EXTERIOR"), *both) == {}
    assert pairs(charge(2, "-3.50", "IOF DE STEAM"), *both) == {2: 3}


def test_a_named_store_that_is_not_there_has_no_pair() -> None:
    assert pairs(charge(2, "-3.50", "IOF DE AMAZON"), charge(3, "-100.00", "STEAM")) == {}


def test_out_of_the_range_days_or_account_is_not_a_pair() -> None:
    iof = charge(2, "-3.50", "IOF COMPRA INTERNACIONAL")
    assert pairs(iof, charge(3, "-1000.00", "STEAM")) == {}
    assert pairs(iof, charge(3, "-20.00", "STEAM")) == {}
    assert pairs(iof, charge(3, "-100.00", "STEAM", day=13)) == {}
    assert pairs(iof, charge(3, "-100.00", "STEAM", account=uuid.UUID(int=9))) == {}
