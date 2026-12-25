"""Corte por data do arquivo importado: o que fica, o que sai e a linha de cada um."""

from datetime import date
from decimal import Decimal

from carteira.adapters.connectors.base import FixedIncomeMovement, ParseError, ParseResult
from carteira.application.import_since import cut_before
from carteira.application.imports import dedupe_keys
from carteira.domain.holdings import HoldingEntry, HoldingEntryKind
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.rights import RightsMove, RightsMoveKind

SINCE = date(2026, 1, 1)
BEFORE = date(2025, 12, 31)


def brl(value: str) -> Money:
    return Money(Decimal(value), Currency.BRL)


def trade(day: date, quantity: str = "10") -> Trade:
    return Trade(day, "ITSA4", TradeSide.BUY, Decimal(quantity), brl("10"), brl("0"))


def full_file() -> ParseResult:
    days = (BEFORE, SINCE)
    return ParseResult(
        trades=[trade(day) for day in days],
        trade_lines=[2, 3],
        events=[
            CorporateEvent(day, "ITSA4", CorporateEventKind.SPLIT, Decimal("10"), Currency.BRL)
            for day in days
        ],
        event_lines=[4, 5],
        income=[IncomeEvent(day, "ITSA4", IncomeKind.DIVIDEND, brl("5")) for day in days],
        fixed_income=[
            FixedIncomeMovement(
                "CDB EXEMPLO",
                AssetClass.RENDA_FIXA,
                HoldingEntry(day, HoldingEntryKind.DEPOSIT, brl("100")),
            )
            for day in days
        ],
        rights=[RightsMove(day, "ITSA1", RightsMoveKind.RECEIVED, Decimal("1")) for day in days],
        errors=[ParseError(9, "Data inválida.")],
        skipped={"Empréstimo": 2},
    )


def test_every_kind_of_line_before_the_date_stays_out_and_the_day_itself_enters() -> None:
    kept, older = cut_before(full_file(), SINCE)

    assert older == 5
    assert [t.trade_date for t in kept.trades] == [SINCE]
    assert [e.event_date for e in kept.events] == [SINCE]
    assert [i.pay_date for i in kept.income] == [SINCE]
    assert [m.entry.entry_date for m in kept.fixed_income] == [SINCE]
    assert [m.day for m in kept.rights] == [SINCE]


def test_the_line_numbers_follow_the_lines_that_stay() -> None:
    kept, _ = cut_before(full_file(), SINCE)

    assert (kept.trade_lines, kept.event_lines) == ([3], [5])
    assert kept.errors == full_file().errors
    assert kept.skipped == {"Empréstimo": 2}


def test_a_reader_without_line_numbers_still_works() -> None:
    kept, older = cut_before(ParseResult(trades=[trade(BEFORE), trade(SINCE)]), SINCE)

    assert (len(kept.trades), kept.trade_lines, older) == (1, [], 1)


def test_the_original_file_is_not_changed() -> None:
    parsed = full_file()
    cut_before(parsed, SINCE)

    assert parsed == full_file()


def test_the_cut_keeps_the_same_keys_so_the_whole_file_later_does_not_duplicate() -> None:
    rows = [trade(BEFORE), trade(BEFORE), trade(SINCE), trade(SINCE), trade(SINCE, "7")]
    kept, _ = cut_before(ParseResult(trades=rows), SINCE)

    assert dedupe_keys(kept.trades) == dedupe_keys(rows)[2:]
