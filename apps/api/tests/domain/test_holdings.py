from datetime import date
from decimal import Decimal, localcontext

import pytest
from hypothesis import given
from hypothesis import strategies as st

from carteira.domain.calendar import YearMonth
from carteira.domain.errors import InvalidTransactionError
from carteira.domain.holdings import (
    HoldingEntry,
    HoldingEntryKind,
    MonthYield,
    ReserveGoal,
    ValuationPeriod,
    combine_monthly,
    cost_lots,
    invested_at,
    monthly_yield,
    months_covered,
    summarize_holding,
    valuation_periods,
)
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money

DEPOSIT = HoldingEntryKind.DEPOSIT
WITHDRAWAL = HoldingEntryKind.WITHDRAWAL
BALANCE = HoldingEntryKind.BALANCE
CLOSE = HoldingEntryKind.CLOSE


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def pct(part: str, whole: str) -> Decimal:
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        return Decimal(part) / Decimal(whole) * 100


def entry(day: date, kind: HoldingEntryKind, amount: str) -> HoldingEntry:
    return HoldingEntry(entry_date=day, kind=kind, amount=brl(amount))


def test_without_balances_value_is_what_was_applied() -> None:
    summary = summarize_holding(
        [
            entry(date(2026, 1, 5), DEPOSIT, "1000"),
            entry(date(2026, 2, 5), WITHDRAWAL, "200"),
        ],
        Currency.BRL,
    )

    assert summary.current_value == brl("800")
    assert summary.yield_amount == brl("0")
    assert summary.as_of is None
    assert not summary.closed


def test_informed_balance_becomes_the_value_and_the_difference_is_yield() -> None:
    summary = summarize_holding(
        [
            entry(date(2026, 1, 5), DEPOSIT, "1000"),
            entry(date(2026, 1, 31), BALANCE, "1010"),
            entry(date(2026, 2, 10), DEPOSIT, "500"),
        ],
        Currency.BRL,
    )

    assert summary.current_value == brl("1510")
    assert summary.yield_amount == brl("10")
    assert summary.as_of == date(2026, 1, 31)
    assert summary.yield_pct == pct("10", "1500")


def test_balance_on_the_same_day_counts_the_flows_of_that_day() -> None:
    summary = summarize_holding(
        [
            entry(date(2026, 1, 31), BALANCE, "1500"),
            entry(date(2026, 1, 31), DEPOSIT, "500"),
            entry(date(2026, 1, 5), DEPOSIT, "1000"),
        ],
        Currency.BRL,
    )

    assert summary.current_value == brl("1500")
    assert summary.yield_amount == brl("0")


def test_redemption_above_the_value_is_yield_and_closes_the_holding() -> None:
    # CDB aplicado em 1.000 e vencido em 1.100, sem nenhum saldo informado no meio.
    summary = summarize_holding(
        [
            entry(date(2025, 1, 5), DEPOSIT, "1000"),
            entry(date(2026, 1, 5), WITHDRAWAL, "1100"),
        ],
        Currency.BRL,
    )

    assert summary.current_value == brl("0")
    assert summary.yield_amount == brl("100")
    assert summary.closed


def test_close_takes_out_whatever_is_there_without_inventing_yield() -> None:
    # Vencimento sem valor no extrato da B3: encerra pelo valor que o investimento tinha.
    summary = summarize_holding(
        [entry(date(2025, 1, 5), DEPOSIT, "1000"), entry(date(2026, 1, 5), CLOSE, "0")],
        Currency.BRL,
    )

    assert (summary.current_value, summary.withdrawals, summary.yield_amount) == (
        brl("0"),
        brl("1000"),
        brl("0"),
    )
    assert summary.closed


def test_balance_on_the_closing_day_sets_the_final_value() -> None:
    summary = summarize_holding(
        [
            entry(date(2025, 1, 5), DEPOSIT, "1000"),
            entry(date(2026, 1, 5), CLOSE, "0"),
            entry(date(2026, 1, 5), BALANCE, "1105.30"),
        ],
        Currency.BRL,
    )

    assert (summary.withdrawals, summary.yield_amount, summary.closed) == (
        brl("1105.30"),
        brl("105.30"),
        True,
    )


def test_close_has_no_amount() -> None:
    with pytest.raises(InvalidTransactionError):
        entry(date(2026, 1, 5), CLOSE, "10")


def test_balance_can_show_a_loss() -> None:
    summary = summarize_holding(
        [entry(date(2026, 1, 5), DEPOSIT, "1000"), entry(date(2026, 2, 1), BALANCE, "900")],
        Currency.BRL,
    )

    assert summary.yield_amount == brl("-100")


def test_empty_holding_is_zero_and_open() -> None:
    summary = summarize_holding([], Currency.USD)

    assert summary.current_value == Money.zero(Currency.USD)
    assert summary.yield_pct is None
    assert not summary.closed


def test_entries_must_be_in_the_holding_currency() -> None:
    usd = HoldingEntry(date(2026, 1, 5), DEPOSIT, Money(Decimal("10"), Currency.USD))

    with pytest.raises(InvalidTransactionError):
        summarize_holding([usd], Currency.BRL)


@pytest.mark.parametrize(
    ("kind", "amount"),
    [(DEPOSIT, "0"), (WITHDRAWAL, "-1"), (BALANCE, "-0.01"), (CLOSE, "-1")],
)
def test_invalid_amounts_are_refused(kind: HoldingEntryKind, amount: str) -> None:
    with pytest.raises(InvalidTransactionError):
        entry(date(2026, 1, 5), kind, amount)


def test_zero_balance_is_allowed() -> None:
    assert entry(date(2026, 1, 5), BALANCE, "0").amount == brl("0")


def test_monthly_yield_comes_from_the_informed_balances() -> None:
    series = monthly_yield(
        [
            entry(date(2026, 1, 5), DEPOSIT, "1000"),
            entry(date(2026, 1, 31), BALANCE, "1010"),
            entry(date(2026, 3, 31), BALANCE, "1030"),
        ],
        Currency.BRL,
        until=YearMonth(2026, 4),
    )

    assert [(str(m.month), m.amount, m.known) for m in series] == [
        ("2026-01", brl("10"), True),
        ("2026-02", brl("0"), False),
        ("2026-03", brl("20"), True),
        ("2026-04", brl("0"), False),
    ]
    # Janeiro (Modified Dietz): o aporte do dia 5 pesa 27 dos 31 dias do mês.
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        january_base = Decimal(1000) * Decimal(27) / Decimal(31)
        assert series[0].pct == Decimal(10) / january_base * 100
    # Março: 20 / 1010 (nenhum fluxo no mês).
    assert series[2].pct == pct("20", "1010")
    assert series[1].pct is None


def test_monthly_series_of_several_holdings_add_up() -> None:
    month = YearMonth(2026, 1)
    combined = combine_monthly(
        [
            [MonthYield(month, brl("10"), brl("1000"), known=True)],
            [MonthYield(month, brl("5"), brl("1500"), known=True)],
        ]
    )

    assert combined == [MonthYield(month, brl("15"), brl("2500"), known=True)]
    assert combined[0].pct == Decimal("0.6")


def test_combined_base_counts_only_holdings_with_balance_in_the_month() -> None:
    # A rendeu 100 sobre 10 mil; B não teve saldo informado no mês: o % é o de A.
    month = YearMonth(2026, 1)
    combined = combine_monthly(
        [
            [MonthYield(month, brl("100"), brl("10000"), known=True)],
            [MonthYield(month, brl("0"), brl("90000"), known=False)],
        ]
    )

    assert combined[0].pct == Decimal(1)


def test_reserve_goal_and_coverage() -> None:
    goal = ReserveGoal(monthly_cost=brl("4000"), months=6)

    assert goal.target == brl("24000")
    assert months_covered(brl("10000"), goal) == Decimal("2.5")


@pytest.mark.parametrize(("cost", "months"), [("0", 6), ("4000", 0), ("4000", 121)])
def test_reserve_goal_limits(cost: str, months: int) -> None:
    with pytest.raises(InvalidTransactionError):
        ReserveGoal(monthly_cost=brl(cost), months=months)


_amounts = st.decimals(min_value=Decimal("0.01"), max_value=Decimal("100000"), places=2)
_kinds = st.sampled_from([DEPOSIT, WITHDRAWAL, BALANCE])


@given(
    st.lists(
        st.tuples(st.integers(min_value=1, max_value=28), _kinds, _amounts),
        max_size=25,
    )
)
def test_value_is_never_negative_and_reconciles_with_the_flows(
    raw: list[tuple[int, HoldingEntryKind, Decimal]],
) -> None:
    entries = [
        HoldingEntry(date(2026, 1, day), kind, brl(str(amount))) for day, kind, amount in raw
    ]

    summary = summarize_holding(entries, Currency.BRL)

    assert summary.current_value.amount >= 0
    assert summary.current_value == (summary.deposits - summary.withdrawals + summary.yield_amount)
    gains = sum((p.gain for p in valuation_periods(entries, Currency.BRL)), brl("0"))
    assert gains == summary.yield_amount


def test_first_balance_without_movements_is_the_opening_value() -> None:
    # Cadastro com "saldo que tenho hoje": é o valor de partida, não rendimento.
    summary = summarize_holding(
        [entry(date(2026, 1, 5), BALANCE, "30000"), entry(date(2026, 2, 5), BALANCE, "30300")],
        Currency.BRL,
    )

    assert (summary.current_value, summary.yield_amount, summary.deposits) == (
        brl("30300"),
        brl("300"),
        brl("30000"),
    )
    assert not summary.incomplete


def test_withdrawal_without_known_capital_is_not_yield() -> None:
    # Extrato que começa no meio: vencimento sem a aplicação no período.
    summary = summarize_holding([entry(date(2026, 1, 5), WITHDRAWAL, "1100")], Currency.BRL)

    assert (summary.current_value, summary.yield_amount) == (brl("0"), brl("0"))
    assert summary.incomplete
    assert summary.closed
    assert valuation_periods([entry(date(2026, 1, 5), WITHDRAWAL, "1100")], Currency.BRL) == []


def test_opening_value_starts_the_first_period() -> None:
    periods = valuation_periods(
        [entry(date(2026, 1, 5), BALANCE, "30000"), entry(date(2026, 2, 5), BALANCE, "30300")],
        Currency.BRL,
    )

    assert [(p.start, p.end, p.gain, p.pct) for p in periods] == [
        (date(2026, 1, 5), date(2026, 2, 5), brl("300"), Decimal(1))
    ]


def test_monthly_pct_counts_only_the_principal_of_a_maturity() -> None:
    series = monthly_yield(
        [
            entry(date(2025, 12, 1), DEPOSIT, "1000"),
            entry(date(2025, 12, 31), BALANCE, "1000"),
            entry(date(2026, 1, 31), WITHDRAWAL, "1100"),
        ],
        Currency.BRL,
        until=YearMonth(2026, 1),
    )

    # Sai o principal (1000) no último dia: pesa 1 dos 31 dias.
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        base = Decimal(1000) - Decimal(1000) / Decimal(31)
        assert series[1].pct == Decimal(100) / base * 100


def test_valuation_periods_go_from_balance_to_balance() -> None:
    periods = valuation_periods(
        [
            entry(date(2026, 1, 2), DEPOSIT, "1000"),
            entry(date(2026, 1, 31), BALANCE, "1010"),
            entry(date(2026, 2, 15), DEPOSIT, "500"),
            entry(date(2026, 3, 31), BALANCE, "1530"),
        ],
        Currency.BRL,
    )

    assert [(p.start, p.end, p.gain) for p in periods] == [
        (date(2026, 1, 2), date(2026, 1, 31), brl("10")),
        (date(2026, 1, 31), date(2026, 3, 31), brl("20")),
    ]
    assert periods[0].pct == Decimal(1)
    # O aporte de 15/02 fica 44 dos 59 dias do período.
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        base = Decimal(1010) + Decimal(500) * Decimal(44) / Decimal(59)
        assert periods[1].base == brl(str(base))


def test_maturity_with_value_ends_a_period_but_a_close_does_not() -> None:
    with_value = valuation_periods(
        [entry(date(2025, 1, 2), DEPOSIT, "1000"), entry(date(2026, 1, 2), WITHDRAWAL, "1100")],
        Currency.BRL,
    )
    without_value = valuation_periods(
        [entry(date(2025, 1, 2), DEPOSIT, "1000"), entry(date(2026, 1, 2), CLOSE, "0")],
        Currency.BRL,
    )

    assert [(p.start, p.end, p.gain) for p in with_value] == [
        (date(2025, 1, 2), date(2026, 1, 2), brl("100"))
    ]
    assert without_value == []


def test_a_new_deposit_after_closing_starts_a_new_period() -> None:
    periods = valuation_periods(
        [
            entry(date(2025, 1, 2), DEPOSIT, "1000"),
            entry(date(2025, 6, 2), CLOSE, "0"),
            entry(date(2025, 7, 1), DEPOSIT, "200"),
            entry(date(2025, 7, 31), BALANCE, "202"),
        ],
        Currency.BRL,
    )

    assert [(p.start, p.end, p.pct) for p in periods] == [
        (date(2025, 7, 1), date(2025, 7, 31), Decimal(1))
    ]


def test_period_without_base_has_no_percentage() -> None:
    period = ValuationPeriod(date(2026, 1, 1), date(2026, 1, 31), brl("0"), brl("0"))

    assert period.pct is None


@pytest.mark.fiscal
def test_a_partial_redemption_lowers_the_cost_proportionally_ignoring_yield() -> None:
    """irpf-007 (dúvida 11): o valor aplicado em 31/12 não leva o rendimento.

    O resgate parcial abate o custo proporcional: 1.000 * 800/1.100 = 727,27.
    """
    entries = [
        entry(date(2025, 2, 3), DEPOSIT, "1000.00"),
        entry(date(2025, 6, 2), BALANCE, "1100.00"),
        entry(date(2025, 8, 1), WITHDRAWAL, "300.00"),
        entry(date(2026, 3, 2), DEPOSIT, "500.00"),
    ]

    assert invested_at(entries, Currency.BRL, date(2024, 12, 31)) == brl("0")
    assert invested_at(entries, Currency.BRL, date(2025, 12, 31)) == brl("727.27")
    assert invested_at(entries, Currency.BRL, date(2026, 12, 31)) == brl("1227.27")


@pytest.mark.fiscal
def test_invested_never_goes_below_zero_when_the_yield_is_redeemed() -> None:
    entries = [
        entry(date(2025, 2, 3), DEPOSIT, "1000.00"),
        entry(date(2025, 6, 2), BALANCE, "1100.00"),
        entry(date(2025, 8, 1), WITHDRAWAL, "1100.00"),
    ]
    closed = [
        entry(date(2025, 2, 3), DEPOSIT, "1000.00"),
        entry(date(2025, 6, 2), BALANCE, "1100.00"),
        entry(date(2025, 8, 1), CLOSE, "0"),
    ]

    assert invested_at(entries, Currency.BRL, date(2025, 12, 31)) == brl("0")
    assert invested_at(closed, Currency.BRL, date(2025, 12, 31)) == brl("0")


@pytest.mark.fiscal
def test_the_starting_balance_counts_as_invested() -> None:
    """Cadastro com "o saldo que tenho hoje": é o valor de partida, conta como aplicado."""
    entries = [entry(date(2025, 2, 3), BALANCE, "5000.00")]

    assert invested_at(entries, Currency.BRL, date(2025, 12, 31)) == brl("5000.00")


@pytest.mark.fiscal
def test_after_the_holding_is_emptied_a_new_deposit_starts_from_zero() -> None:
    entries = [
        entry(date(2025, 2, 3), DEPOSIT, "1000.00"),
        entry(date(2025, 6, 2), BALANCE, "1100.00"),
        entry(date(2025, 8, 1), WITHDRAWAL, "1100.00"),
        entry(date(2025, 9, 1), DEPOSIT, "500.00"),
    ]
    lost = [
        entry(date(2025, 2, 3), DEPOSIT, "1000.00"),
        entry(date(2025, 6, 2), BALANCE, "900.00"),
        entry(date(2025, 8, 1), CLOSE, "0"),
    ]

    assert invested_at(entries, Currency.BRL, date(2025, 12, 31)) == brl("500.00")
    assert invested_at(lost, Currency.BRL, date(2025, 12, 31)) == brl("0")


@pytest.mark.fiscal
def test_redeeming_more_than_was_invested_keeps_the_proportional_cost() -> None:
    """Resgate maior que o aplicado, com o investimento aberto: fica o custo de 300/1.500."""
    entries = [
        entry(date(2025, 2, 3), DEPOSIT, "1000.00"),
        entry(date(2025, 6, 2), BALANCE, "1500.00"),
        entry(date(2025, 8, 1), WITHDRAWAL, "1200.00"),
    ]

    assert summarize_holding(entries, Currency.BRL).current_value == brl("300.00")
    assert invested_at(entries, Currency.BRL, date(2025, 12, 31)) == brl("200.00")


@pytest.mark.fiscal
def test_a_partial_redemption_after_a_loss_keeps_the_proportional_cost() -> None:
    """Saldo abaixo do aplicado: resgatar metade do saldo abate metade do custo."""
    entries = [
        entry(date(2025, 2, 3), DEPOSIT, "1000.00"),
        entry(date(2025, 6, 2), BALANCE, "900.00"),
        entry(date(2025, 8, 1), WITHDRAWAL, "450.00"),
    ]

    assert invested_at(entries, Currency.BRL, date(2025, 12, 31)) == brl("500.00")


@pytest.mark.fiscal
def test_the_invested_amount_is_rounded_to_cents() -> None:
    entries = [
        entry(date(2025, 2, 3), DEPOSIT, "100.00"),
        entry(date(2025, 6, 2), BALANCE, "300.00"),
        entry(date(2025, 8, 1), WITHDRAWAL, "100.00"),
    ]

    assert invested_at(entries, Currency.BRL, date(2025, 12, 31)) == brl("66.67")


@pytest.mark.fiscal
def test_rounding_happens_only_at_the_end() -> None:
    """Arredondar a cada resgate daria 33,34 (66,67 * 100/200 = 33,335); exato dá 33,33."""
    entries = [
        entry(date(2025, 2, 3), DEPOSIT, "100.00"),
        entry(date(2025, 6, 2), BALANCE, "300.00"),
        entry(date(2025, 8, 1), WITHDRAWAL, "100.00"),
        entry(date(2025, 9, 1), WITHDRAWAL, "100.00"),
    ]

    assert invested_at(entries, Currency.BRL, date(2025, 12, 31)) == brl("33.33")


@pytest.mark.fiscal
def test_half_a_cent_rounds_to_even() -> None:
    """10,05 * 10,05/20,10 = 5,025: meio para o par dá 5,02."""
    entries = [
        entry(date(2025, 2, 3), DEPOSIT, "10.05"),
        entry(date(2025, 6, 2), BALANCE, "20.10"),
        entry(date(2025, 8, 1), WITHDRAWAL, "10.05"),
    ]

    assert invested_at(entries, Currency.BRL, date(2025, 12, 31)) == brl("5.02")


@pytest.mark.fiscal
def test_a_redemption_without_known_capital_does_not_move_the_invested_amount() -> None:
    """Extrato que começa no meio: o resgate sem aplicação lançada não move o aplicado."""
    entries = [
        entry(date(2025, 2, 3), WITHDRAWAL, "300.00"),
        entry(date(2025, 3, 3), DEPOSIT, "1000.00"),
    ]

    assert invested_at(entries, Currency.BRL, date(2025, 12, 31)) == brl("1000.00")


@pytest.mark.fiscal
def test_without_a_balance_before_the_redemption_the_last_known_value_is_used() -> None:
    """Limite documentado (irpf-007): sem saldo informado, a proporção usa o valor conhecido
    (só os aportes), e o resgate abate o valor cheio."""
    entries = [
        entry(date(2025, 2, 3), DEPOSIT, "1000.00"),
        entry(date(2025, 8, 1), WITHDRAWAL, "300.00"),
    ]

    assert invested_at(entries, Currency.BRL, date(2025, 12, 31)) == brl("700.00")


@pytest.mark.fiscal
def test_cost_lots_keep_each_application_date_and_shrink_proportionally() -> None:
    """rf-001: cada aplicação com a sua data; o resgate parcial reduz todos os lotes na
    mesma proporção (a regra do valor aplicado, irpf-007)."""
    entries = [
        entry(date(2025, 2, 3), DEPOSIT, "1000.00"),
        entry(date(2025, 6, 2), BALANCE, "1100.00"),
        entry(date(2025, 8, 1), WITHDRAWAL, "300.00"),
        entry(date(2026, 3, 2), DEPOSIT, "500.00"),
    ]

    lots = cost_lots(entries, Currency.BRL, date(2026, 12, 31))

    assert [day for day, _ in lots] == [date(2025, 2, 3), date(2026, 3, 2)]
    assert lots[0][1].quantize(Decimal("0.01")) == Decimal("727.27")
    assert lots[1][1] == Decimal("500.00")
    assert cost_lots(entries, Currency.BRL, date(2024, 12, 31)) == []


@pytest.mark.fiscal
def test_cost_lots_restart_after_the_holding_is_emptied() -> None:
    entries = [
        entry(date(2025, 2, 3), BALANCE, "1000.00"),
        entry(date(2025, 5, 2), WITHDRAWAL, "1000.00"),
        entry(date(2025, 9, 1), DEPOSIT, "800.00"),
    ]

    assert cost_lots(entries, Currency.BRL, date(2025, 12, 31)) == [
        (date(2025, 9, 1), Decimal("800.00"))
    ]
