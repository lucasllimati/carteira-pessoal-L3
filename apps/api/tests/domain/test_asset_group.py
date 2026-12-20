from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.asset_group import (
    InvalidGroupError,
    check_group,
    grouped,
    is_rights_code,
    parents,
)
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import Currency, Money


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("HGLG12", True),
        ("HGLG13", True),
        ("HGLG14", True),
        ("HGLG15", True),
        ("PETR1", True),
        ("PETR2", True),
        ("PETR9", True),
        ("PETR10", True),
        ("HGLG11", False),
        ("PETR4", False),
        ("AAPL34", False),
        ("BOVA11", False),
        ("XYZ", False),
    ],
)
def test_rights_and_receipt_codes_by_their_ending(code: str, expected: bool) -> None:
    assert is_rights_code(code) is expected


def test_a_fund_receipt_joins_the_fund_of_the_same_root() -> None:
    codes = {"HGLG11", "HGLG12", "HGLG13", "HGLG14", "MXRF11"}

    assert parents(codes, {}) == {"HGLG12": "HGLG11", "HGLG13": "HGLG11", "HGLG14": "HGLG11"}


def test_a_stock_right_joins_its_share_class() -> None:
    codes = {"ITUB3", "ITUB4", "ITUB1", "ITUB2", "ITUB9", "ITUB10"}

    assert parents(codes, {}) == {
        "ITUB1": "ITUB3",
        "ITUB9": "ITUB3",
        "ITUB2": "ITUB4",
        "ITUB10": "ITUB4",
    }


def test_without_the_expected_class_the_only_code_of_the_root_is_used() -> None:
    assert parents({"ASBR3", "ASBR2"}, {}) == {"ASBR2": "ASBR3"}


def test_two_candidates_and_none_expected_stay_apart() -> None:
    assert parents({"ABCD5", "ABCD6", "ABCD2"}, {}) == {}


def test_a_right_alone_stays_apart() -> None:
    assert parents({"MXRF12"}, {}) == {}


def test_by_hand_a_code_joins_another_and_can_be_kept_apart() -> None:
    codes = {"HGLG11", "HGLG13", "ABCD11", "XPTO11"}
    manual = {"HGLG13": "HGLG13", "XPTO11": "ABCD11"}

    assert parents(codes, manual) == {"XPTO11": "ABCD11"}


def test_a_chain_ends_at_the_top_code() -> None:
    codes = {"HGLG11", "HGLG13", "NEWW11"}

    assert parents(codes, {"HGLG11": "NEWW11"}) == {"HGLG11": "NEWW11", "HGLG13": "NEWW11"}


def test_grouped_keeps_the_events_and_changes_only_the_code() -> None:
    event = IncomeEvent(
        ticker="HGLG13",
        pay_date=date(2026, 3, 13),
        kind=IncomeKind.FII_INCOME,
        amount=Money(Decimal("8.40"), Currency.BRL),
    )

    [moved] = grouped([event], {"HGLG13": "HGLG11"})

    assert (moved.ticker, moved.amount, moved.pay_date) == ("HGLG11", event.amount, event.pay_date)


@pytest.mark.parametrize(
    ("manual", "code", "parent", "message"),
    [
        ({}, "HGLG13", "", "código"),
        ({"HGLG11": "NEWW11"}, "HGLG13", "HGLG11", "NEWW11"),
        ({"HGLG13": "HGLG11"}, "HGLG11", "ABCD11", "HGLG13"),
    ],
)
def test_check_group_refuses_chains_and_empty_codes(
    manual: dict[str, str], code: str, parent: str, message: str
) -> None:
    with pytest.raises(InvalidGroupError, match=message):
        check_group(manual, code, parent)


def test_check_group_accepts_keeping_a_code_apart_and_redirecting() -> None:
    check_group({}, "HGLG13", "HGLG13")
    check_group({"HGLG13": "HGLG11"}, "HGLG13", "ABCD11")


def test_check_group_refuses_grouping_the_main_code_with_its_own_receipt() -> None:
    with pytest.raises(InvalidGroupError, match="HGLG13 já conta com HGLG11"):
        check_group({}, "HGLG11", "HGLG13", {"HGLG13": "HGLG11"})
