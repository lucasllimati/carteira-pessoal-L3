"""Nota de corretagem: rateio das taxas e casamento com os lançamentos já importados."""

from datetime import date, timedelta
from decimal import Decimal

import pytest

from carteira.domain.brokerage import (
    MAX_OFFERED,
    MAX_SAME,
    NEAR_DAYS,
    BrokerageNote,
    Known,
    MatchStatus,
    MissingReason,
    NoteTrade,
    TooManyAlikeError,
    apportion,
    apportion_withholding,
    earlier_picks,
    is_subscription_right,
    match_trades,
)
from carteira.domain.ledger import TradeSide

PREGAO = date(2026, 3, 10)
LIQUIDA = date(2026, 3, 12)


def trade(
    quantity: str, price: str, *, side: TradeSide = TradeSide.BUY, ticker: str | None = None
) -> NoteTrade:
    value = Decimal(quantity) * Decimal(price)
    return NoteTrade(side, ticker, ticker or "EMPRESA ON", Decimal(quantity), Decimal(price), value)


def known(
    key: str,
    quantity: str,
    price: str,
    *,
    day: date = LIQUIDA,
    side: TradeSide = TradeSide.BUY,
    ticker: str = "ITSA4",
    settled: bool | None = None,
) -> Known:
    """Por padrão, como o extrato: dia da liquidação é data de liquidação."""
    came_settled = day == LIQUIDA if settled is None else settled
    return Known(key, day, ticker, side, Decimal(quantity), Decimal(price), came_settled)


@pytest.mark.fiscal
def test_costs_are_split_by_value_and_add_up_to_the_cent() -> None:
    """Perguntão IRPF 2026, pergunta 708; IN RFB 1.585/2015, art. 56 (caso custos-001)."""
    trades = [trade("100", "10.00"), trade("100", "10.00"), trade("100", "10.00")]

    shares = apportion(trades, Decimal("1.00"))

    assert shares == [Decimal("0.34"), Decimal("0.33"), Decimal("0.33")]


@pytest.mark.fiscal
def test_a_bigger_trade_takes_a_bigger_share() -> None:
    """Perguntão IRPF 2026, pergunta 708 (caso custos-001)."""
    shares = apportion([trade("300", "10.00"), trade("100", "10.00")], Decimal("4.00"))

    assert shares == [Decimal("3.00"), Decimal("1.00")]


@pytest.mark.fiscal
def test_buys_and_sales_share_by_their_gross_value() -> None:
    """Perguntão IRPF 2026, pergunta 708 (caso custos-001)."""
    trades = [trade("100", "10.00"), trade("300", "10.00", side=TradeSide.SELL)]

    assert apportion(trades, Decimal("4.00")) == [Decimal("1.00"), Decimal("3.00")]


def test_no_cost_gives_zero_to_each() -> None:
    assert apportion([trade("1", "5.00")], Decimal(0)) == [Decimal("0.00")]


def test_matches_by_settlement_date_quantity_and_price_without_a_ticker() -> None:
    [found] = match_trades([trade("100", "10.00")], [known("a", "100", "10.00")], PREGAO, LIQUIDA)

    assert (found.status, found.keys) == (MatchStatus.MATCHED, ("a",))


def test_matches_by_the_trade_date_too() -> None:
    [found] = match_trades(
        [trade("100", "10.00")], [known("a", "100", "10.00", day=PREGAO)], PREGAO, LIQUIDA
    )

    assert found.status is MatchStatus.MATCHED


@pytest.mark.parametrize(
    ("other", "offered"),
    [
        (known("a", "101", "10.00"), ("a",)),  # outra quantidade: dá para ligar à mão
        (known("a", "100", "10.02"), ("a",)),  # outro preço: idem
        (known("a", "100", "10.00", side=TradeSide.SELL), ()),
        (known("a", "100", "10.00", day=date(2026, 3, 20)), ()),
    ],
)
def test_a_different_trade_is_not_matched(other: Known, offered: tuple[str, ...]) -> None:
    [found] = match_trades([trade("100", "10.00")], [other], PREGAO, LIQUIDA)

    assert (found.status, found.keys) == (MatchStatus.MISSING, offered)


@pytest.mark.parametrize(
    "other",
    [
        known("a", "100", "10.00", day=LIQUIDA, settled=False),  # negócio de outro pregão
        known("a", "100", "10.00", day=PREGAO, settled=True),  # liquidação de outra nota
    ],
)
def test_a_trade_on_another_day_is_only_offered_for_confirmation(other: Known) -> None:
    [found] = match_trades([trade("100", "10.00")], [other], PREGAO, LIQUIDA)

    assert (found.status, found.near) == (MatchStatus.AMBIGUOUS, True)


def test_two_candidates_are_left_for_the_person_to_choose() -> None:
    options = [known("a", "100", "10.00"), known("b", "100", "10.00", ticker="PETR4")]

    [found] = match_trades([trade("100", "10.00")], options, PREGAO, LIQUIDA)

    assert (found.status, found.keys) == (MatchStatus.AMBIGUOUS, ("a", "b"))


def test_the_ticker_of_the_note_decides_between_candidates() -> None:
    options = [known("a", "10", "50.00", ticker="HGLG11"), known("b", "10", "50.00")]

    [found] = match_trades([trade("10", "50.00", ticker="HGLG11")], options, PREGAO, LIQUIDA)

    assert found.keys == ("a",)


def test_two_equal_lines_take_the_two_equal_trades() -> None:
    lines = [trade("10", "50.00", ticker="HGLG11"), trade("10", "50.00", ticker="HGLG11")]
    options = [
        known("a", "10", "50.00", ticker="HGLG11"),
        known("b", "10", "50.00", ticker="HGLG11"),
    ]

    found = match_trades(lines, options, PREGAO, LIQUIDA)

    assert sorted(m.keys[0] for m in found) == ["a", "b"]


@pytest.mark.parametrize(
    ("applied", "expected"),
    [((), [None, None]), (("b",), ["b", None]), (("a", "b"), ["a", "b"])],
)
def test_ambiguous_lines_remember_the_trades_they_got_before(
    applied: tuple[str, ...], expected: list[str | None]
) -> None:
    lines = [trade("100", "10.00"), trade("100", "10.00")]
    options = [known("a", "100", "10.00"), known("b", "100", "10.00", ticker="PETR4")]

    found = match_trades(lines, options, PREGAO, LIQUIDA)

    assert earlier_picks(found, applied) == expected


def test_too_many_equal_trades_on_a_day_are_refused() -> None:
    options = [known(str(i), "1", "10.00") for i in range(MAX_SAME + 1)]

    with pytest.raises(TooManyAlikeError):
        match_trades([trade("1", "10.00")], options, PREGAO, LIQUIDA)


def test_an_ambiguous_line_offers_a_limited_list() -> None:
    options = [known(str(i), "1", "10.00", ticker=f"AAAA{i % 9}") for i in range(MAX_OFFERED + 5)]

    [found] = match_trades([trade("1", "10.00")], options, PREGAO, LIQUIDA)

    assert (found.status, len(found.keys)) == (MatchStatus.AMBIGUOUS, MAX_OFFERED)


def test_lines_that_b3_added_together_match_one_trade() -> None:
    lines = [trade("30", "10.00"), trade("70", "10.00")]

    found = match_trades(lines, [known("a", "100", "10.00")], PREGAO, LIQUIDA)

    assert [(m.status, m.keys) for m in found] == [(MatchStatus.MATCHED, ("a",))] * 2


def test_the_sum_on_the_exact_day_wins_over_one_line_matching_a_later_trade() -> None:
    """A B3 juntou as seis compras do dia (16 cotas) na liquidação; um lançamento de 5 quatro
    dias depois é de outra nota. A linha de 5 não pode ir para ele e quebrar a soma."""
    sizes = ("1", "2", "6", "5", "1", "1")
    lines = [trade(size, "156.75", ticker="ABCD11") for size in sizes]
    later = LIQUIDA + timedelta(days=4)  # segunda-feira
    wallet = [
        known("dia", "16", "156.75", ticker="ABCD11"),
        known("depois", "5", "156.75", ticker="ABCD11", day=later, settled=True),
    ]

    found = match_trades(lines, wallet, PREGAO, LIQUIDA)

    assert [(m.status, m.keys, m.near) for m in found] == [
        (MatchStatus.MATCHED, ("dia",), False)
    ] * len(sizes)


def test_the_next_note_keeps_the_later_trade_its_lines_add_up_to() -> None:
    later = LIQUIDA + timedelta(days=4)  # segunda-feira
    wallet = [
        known("dia", "16", "156.75", ticker="ABCD11"),
        known("depois", "5", "156.75", ticker="ABCD11", day=later, settled=True),
    ]
    first = [trade(size, "156.75", ticker="ABCD11") for size in ("1", "2", "6", "5", "1", "1")]
    second = [trade(size, "156.75", ticker="ABCD11") for size in ("1", "4")]
    found = match_trades(first, wallet, PREGAO, LIQUIDA)
    taken = {m.keys[0] for m in found if m.status is MatchStatus.MATCHED}

    after = match_trades(second, wallet, LIQUIDA, later, taken)

    assert [(m.status, m.keys) for m in after] == [(MatchStatus.MATCHED, ("depois",))] * 2


def test_a_line_still_matches_a_later_trade_when_the_day_has_nothing_for_it() -> None:
    later = LIQUIDA + timedelta(days=4)  # segunda-feira
    wallet = [
        known("dia", "16", "156.75", ticker="ABCD11"),
        known("depois", "5", "156.75", ticker="ABCD11", day=later, settled=True),
    ]
    lines = [trade("16", "156.75", ticker="ABCD11"), trade("5", "156.75", ticker="ABCD11")]

    found = match_trades(lines, wallet, PREGAO, LIQUIDA)

    assert [(m.keys, m.near) for m in found] == [(("dia",), False), (("depois",), True)]


@pytest.mark.fiscal
@pytest.mark.parametrize(
    ("retained", "shares"),
    [(True, ["0.03", "0.03", "0.02", None]), (False, [None, None, None, None])],
)
def test_the_withholding_of_a_note_is_shared_by_its_sales_only(
    retained: bool, shares: list[str | None]
) -> None:
    """irrf-006. IRRF de R$ 0,08 em três vendas iguais e uma compra: fecha no centavo."""
    sale = trade("55", "10.00", side=TradeSide.SELL)
    lines = (sale, sale, sale, trade("100", "10.00"))
    day = date(2026, 3, 10)
    note = BrokerageNote("1", day, day, lines, Decimal(0), Decimal("0.08"), retained)

    found = apportion_withholding(note)

    assert found == [None if s is None else Decimal(s) for s in shares]


def test_a_missing_line_says_the_wallet_has_nothing_on_those_days() -> None:
    """Sem nenhum negócio nos dias da nota: falta importar o período (ou é outra carteira)."""
    [found] = match_trades(
        [trade("100", "10.00")],
        [known("a", "100", "10.00", day=date(2026, 3, 25))],
        PREGAO,
        LIQUIDA,
    )

    assert (found.status, found.reason) == (MatchStatus.MISSING, MissingReason.NO_TRADES)


def test_a_missing_line_says_there_is_no_such_asset_on_those_days() -> None:
    lines = [trade("100", "10.00", ticker="HGBS11")]

    [found] = match_trades(lines, [known("a", "100", "10.00", ticker="ITSA4")], PREGAO, LIQUIDA)

    assert found.reason is MissingReason.NO_ASSET


def test_the_other_side_counts_as_no_such_asset() -> None:
    lines = [trade("100", "10.00", ticker="ITSA4")]
    sale = known("a", "100", "10.00", side=TradeSide.SELL)

    [found] = match_trades(lines, [sale], PREGAO, LIQUIDA)

    assert found.reason is MissingReason.NO_ASSET


def test_a_missing_line_says_quantity_or_price_differ() -> None:
    lines = [trade("100", "10.00", ticker="ITSA4")]

    [found] = match_trades(lines, [known("a", "90", "10.00")], PREGAO, LIQUIDA)

    assert found.reason is MissingReason.DIFFERENT


def test_a_missing_line_says_the_trade_went_to_another_line() -> None:
    """Duas linhas iguais e um lançamento só: a segunda fica sem, porque o único já foi usado."""
    lines = [trade("100", "10.00", ticker="ITSA4"), trade("100", "10.00", ticker="ITSA4")]

    found = match_trades(lines, [known("a", "100", "10.00")], PREGAO, LIQUIDA)

    assert [m.reason for m in found] == [None, MissingReason.TAKEN]


def test_a_trade_taken_by_another_note_does_not_match_and_explains_why() -> None:
    lines = [trade("100", "10.00", ticker="ITSA4")]

    [found] = match_trades(lines, [known("a", "100", "10.00")], PREGAO, LIQUIDA, taken={"a"})

    assert (found.status, found.reason) == (MatchStatus.MISSING, MissingReason.TAKEN)


def test_a_statement_trade_a_few_days_off_matches_when_the_note_names_the_asset() -> None:
    lines = [trade("6", "98.00", ticker="HGRE11")]
    saved = [known("a", "6", "98.00", day=date(2026, 3, 14), ticker="HGRE11", settled=True)]

    found = match_trades(lines, saved, PREGAO, LIQUIDA)

    assert found[0].status is MatchStatus.MATCHED
    assert found[0].keys == ("a",)
    assert found[0].near


def test_a_trade_on_the_exact_day_wins_over_one_a_few_days_off() -> None:
    lines = [trade("6", "98.00", ticker="HGRE11")]
    saved = [
        known("near", "6", "98.00", day=date(2026, 3, 13), ticker="HGRE11", settled=True),
        known("exact", "6", "98.00", ticker="HGRE11"),
    ]

    found = match_trades(lines, saved, PREGAO, LIQUIDA)

    assert found[0].keys == ("exact",)
    assert not found[0].near


def test_a_trade_off_by_more_than_the_window_does_not_match() -> None:
    lines = [trade("6", "98.00", ticker="HGRE11")]
    day = LIQUIDA + timedelta(days=NEAR_DAYS + 1)
    saved = [known("a", "6", "98.00", day=day, ticker="HGRE11", settled=True)]

    found = match_trades(lines, saved, PREGAO, LIQUIDA)

    assert found[0].status is MatchStatus.MISSING
    assert found[0].reason is MissingReason.NO_TRADES


def test_a_line_without_the_asset_only_offers_a_trade_a_few_days_off() -> None:
    lines = [trade("10", "100.00")]
    saved = [known("a", "10", "100.00", day=date(2026, 3, 9), settled=False)]

    found = match_trades(lines, saved, PREGAO, LIQUIDA)

    assert found[0].status is MatchStatus.AMBIGUOUS
    assert found[0].keys == ("a",)
    assert found[0].near


def test_a_trade_a_few_days_off_explains_a_missing_line() -> None:
    lines = [trade("10", "100.00", ticker="ITSA4")]
    saved = [known("a", "3", "100.00", day=date(2026, 3, 15), settled=True)]

    found = match_trades(lines, saved, PREGAO, LIQUIDA)

    assert found[0].reason is MissingReason.DIFFERENT


def test_a_different_line_offers_the_same_asset_trades_to_link_by_hand() -> None:
    lines = [trade("10", "9.85", ticker="ITSA4")]
    saved = [
        known("far", "12", "9.80", day=date(2026, 3, 15), settled=True),
        known("close", "9", "9.90"),
        known("other", "10", "9.85", ticker="PETR4"),
    ]

    [found] = match_trades(lines, saved, PREGAO, LIQUIDA)

    assert (found.status, found.reason) == (MatchStatus.MISSING, MissingReason.DIFFERENT)
    assert found.keys == ("close", "far")


def test_a_missing_line_without_the_asset_offers_nothing_to_link() -> None:
    [found] = match_trades([trade("10", "9.85")], [], PREGAO, LIQUIDA)

    assert found.keys == ()


def titled(title: str, ticker: str | None = None) -> NoteTrade:
    return NoteTrade(TradeSide.SELL, ticker, title, Decimal(2), Decimal("0.50"), Decimal(1))


@pytest.mark.parametrize(
    "line",
    [
        titled("FII MAXI REN MXRF12 CI", "MXRF12"),  # direito de FII: 12 a 15
        titled("EMPRESA INVENTADA DO 11,55"),  # direito ordinário com o preço de referência
        titled("EMPRESA INVENTADA DP 9,80"),
        titled("EMPRESA INVENTADA DIR ON"),
        titled("EMPRESA INVENTADA REC PN"),
    ],
)
def test_a_subscription_right_line_is_told_apart(line: NoteTrade) -> None:
    assert is_subscription_right(line)
    [found] = match_trades([line], [], PREGAO, LIQUIDA)
    assert (found.status, found.reason) == (MatchStatus.MISSING, MissingReason.RIGHTS)


@pytest.mark.parametrize(
    "line",
    [
        titled("BANCO DO BRASIL ON NM"),  # "DO" do nome, sem preço depois
        titled("FII INVENTADO ABCD11 CI", "ABCD11"),
        titled("EMPRESA INVENTADA PN N1", "WXYZ4"),
    ],
)
def test_a_common_line_is_not_a_subscription_right(line: NoteTrade) -> None:
    assert not is_subscription_right(line)
