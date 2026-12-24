"""Apuração mensal de renda variável (operações comuns e FII), IRRF e DARF.

Cada caso fiscal tem um arquivo em `docs/fiscal/casos/` com a fonte legal.
"""

from datetime import date
from decimal import Decimal

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from carteira.domain.calendar import YearMonth
from carteira.domain.errors import InvalidTransactionError
from carteira.domain.money import Currency, Money
from carteira.domain.tax.monthly import MonthTax, TaxableSale, WithholdingSource, monthly_tax
from carteira.domain.tax.rules import SaleKind, TaxPool

STOCK, ETF, BDR, FII = SaleKind.STOCK, SaleKind.ETF, SaleKind.BDR, SaleKind.FII
COMMON = TaxPool.COMMON


def brl(amount: str) -> Money:
    return Money(Decimal(amount), Currency.BRL)


def sale(
    day: date,
    kind: SaleKind = STOCK,
    *,
    gross: str,
    profit: str,
    ticker: str = "ITSA4",
    settlement: bool = False,
    withheld: str | None = None,
    missing: bool = False,
    may_change: bool = False,
    day_trade: bool = False,
) -> TaxableSale:
    return TaxableSale(
        day=day,
        ticker=ticker,
        kind=kind,
        gross=brl(gross),
        profit=brl(profit),
        settlement_date=settlement,
        withheld=None if withheld is None else brl(withheld),
        cost_pending=missing,
        cost_may_change=may_change,
        day_trade=day_trade,
    )


def only(months: list[MonthTax]) -> MonthTax:
    assert len(months) == 1
    return months[0]


@pytest.mark.fiscal
def test_stock_sales_up_to_the_limit_are_exempt() -> None:
    """acoes-001. Lei 11.033/2004, art. 3º, I: vendas de ações no mês até R$ 20 mil."""
    month = only(monthly_tax([sale(date(2026, 1, 12), gross="15000.00", profit="3000.00")]))

    assert month.stock_sales == brl("15000.00")
    assert month.stock_exempt is True
    assert month.pools[COMMON].exempt_gain == brl("3000.00")
    assert month.pools[COMMON].taxable == brl("0")
    assert month.tax_due == brl("0")
    assert month.darf == brl("0")
    assert month.due_date is None


@pytest.mark.fiscal
def test_stock_sales_above_the_limit_pay_15_percent_minus_withholding() -> None:
    """acoes-002. Lei 11.033/2004, art. 2º, II (15%) e § 1º (IRRF de 0,005%)."""
    month = only(monthly_tax([sale(date(2026, 2, 10), gross="30000.00", profit="4000.00")]))

    assert month.stock_exempt is False
    assert month.pools[COMMON].taxable == brl("4000.00")
    assert month.tax_due == brl("600.00")
    assert month.withholding == brl("1.50")
    assert month.darf == brl("598.50")
    assert month.darf_code == "6015"
    assert month.due_date == date(2026, 3, 31)


@pytest.mark.fiscal
def test_a_loss_is_carried_and_offsets_the_next_gain() -> None:
    """acoes-003. Prejuízo compensado com ganhos dos meses seguintes da mesma categoria."""
    march, april = monthly_tax(
        [
            sale(date(2026, 3, 10), gross="25000.00", profit="-2000.00"),
            sale(date(2026, 4, 14), gross="30000.00", profit="5000.00"),
        ]
    )

    assert march.pools[COMMON].loss_after == brl("2000.00")
    assert march.darf == brl("0")
    assert april.pools[COMMON].loss_used == brl("2000.00")
    assert april.pools[COMMON].taxable == brl("3000.00")
    assert april.tax_due == brl("450.00")
    # IRRF de abril (1,50) + o de março que sobrou (1,25: mês sem imposto).
    assert april.withholding_used == brl("2.75")
    assert april.darf == brl("447.25")
    assert april.due_date == date(2026, 5, 29)  # 30 e 31/5/2026 caem no fim de semana


@pytest.mark.fiscal
def test_fii_gain_pays_20_percent_without_exemption() -> None:
    """fii-001. Lei 8.668/1993, art. 18: 20% sobre o ganho, sem a isenção das ações."""
    month = only(
        monthly_tax(
            [sale(date(2026, 1, 20), FII, gross="5000.00", profit="1000.00", ticker="HGLG11")]
        )
    )

    assert month.pools[TaxPool.FII].taxable == brl("1000.00")
    assert month.tax_due == brl("200.00")
    assert month.withholding == brl("0")  # 0,25 de IRRF: dispensado (até R$ 1,00)
    assert month.darf == brl("200.00")
    assert month.due_date == date(2026, 2, 27)


@pytest.mark.fiscal
def test_fii_loss_does_not_offset_stock_gains() -> None:
    """fii-002. Prejuízo de FII só compensa ganho de FII."""
    month = only(
        monthly_tax(
            [
                sale(date(2026, 6, 10), gross="30000.00", profit="3000.00"),
                sale(date(2026, 6, 11), FII, gross="10000.00", profit="-1000.00", ticker="HGLG11"),
            ]
        )
    )

    assert month.pools[COMMON].taxable == brl("3000.00")
    assert month.pools[TaxPool.FII].loss_after == brl("1000.00")
    assert month.tax_due == brl("450.00")


@pytest.mark.fiscal
def test_etf_gain_is_taxed_and_does_not_count_for_the_stock_limit() -> None:
    """etf-001. ETF fora da isenção e fora do limite de R$ 20 mil das ações."""
    month = only(
        monthly_tax(
            [
                sale(date(2026, 7, 8), gross="10000.00", profit="500.00"),
                sale(date(2026, 7, 9), ETF, gross="15000.00", profit="800.00", ticker="BOVA11"),
            ]
        )
    )

    assert month.stock_sales == brl("10000.00")
    assert month.stock_exempt is True
    assert month.pools[COMMON].exempt_gain == brl("500.00")
    assert month.pools[COMMON].taxable == brl("800.00")
    assert month.tax_due == brl("120.00")


@pytest.mark.fiscal
def test_bdr_gain_is_taxed_like_etf() -> None:
    """bdr-001. BDR em operações comuns: 15%, sem a isenção das ações."""
    month = only(
        monthly_tax(
            [sale(date(2026, 8, 5), BDR, gross="8000.00", profit="400.00", ticker="AAPL34")]
        )
    )

    assert month.tax_due == brl("60.00")


@pytest.mark.fiscal
def test_selling_rights_pays_15_percent_and_never_uses_the_stock_exemption() -> None:
    """direitos-001. SC Cosit 166/2021: 15% sobre o ganho, fora das isenções; o valor
    vendido de direitos não entra no limite de R$ 20 mil das ações."""
    month = only(
        monthly_tax(
            [
                sale(date(2026, 8, 5), gross="10000.00", profit="1000.00"),
                sale(
                    date(2026, 8, 6),
                    SaleKind.RIGHTS,
                    gross="15000.00",
                    profit="3000.00",
                    ticker="ABCB1",
                ),
            ]
        )
    )

    assert (month.stock_sales, month.stock_exempt) == (brl("10000.00"), True)
    assert month.tax_due == brl("450.00")
    # IRRF estimado de 0,005% sobre todas as alienações em bolsa (IN 1.585, art. 63):
    # 25.000 x 0,00005 = 1,25 (acima de R$ 1,00, não é dispensado).
    assert (month.withholding, month.darf) == (brl("1.25"), brl("448.75"))


@pytest.mark.fiscal
def test_rights_of_a_fii_quota_go_to_common_operations_and_offset_stock_losses() -> None:
    """direitos-001. A ementa vale também para direitos de cotas de FII: 15%, nas operações
    comuns (não nos 20% dos FIIs); compensa com o prejuízo das ações."""
    month = only(
        monthly_tax(
            [
                sale(date(2026, 8, 5), gross="25000.00", profit="-100.00"),
                sale(
                    date(2026, 8, 6),
                    SaleKind.RIGHTS,
                    gross="300.00",
                    profit="200.00",
                    ticker="HGLG12",
                ),
            ]
        )
    )

    assert month.pools[COMMON].taxable == brl("100.00")
    assert month.tax_due == brl("15.00")


@pytest.mark.fiscal
def test_darf_below_the_minimum_is_added_to_the_next_month() -> None:
    """darf-001. Lei 9.430/1996, art. 68: DARF abaixo de R$ 10 soma-se aos seguintes."""
    september, october = monthly_tax(
        [
            sale(date(2026, 9, 9), gross="21000.00", profit="50.00"),
            sale(date(2026, 10, 7), gross="22000.00", profit="40.00"),
        ]
    )

    assert september.tax_due == brl("7.50")
    assert september.withholding == brl("1.05")
    assert september.darf == brl("0")
    assert september.carried_out == brl("6.45")
    assert september.due_date is None
    assert october.carried_in == brl("6.45")
    assert october.darf == brl("11.35")  # 6,00 - 1,10 + 6,45
    assert october.due_date == date(2026, 11, 30)


@pytest.mark.fiscal
def test_stock_loss_in_an_exempt_month_is_still_carried() -> None:
    """acoes-004. Prejuízo de ações em mês com vendas até R$ 20 mil é compensável."""
    may, june = monthly_tax(
        [
            sale(date(2026, 5, 6), gross="10000.00", profit="-1000.00"),
            sale(date(2026, 6, 3), gross="30000.00", profit="2000.00"),
        ]
    )

    assert may.stock_exempt is True
    assert may.pools[COMMON].exempt_gain == brl("0")
    assert may.pools[COMMON].loss_after == brl("1000.00")
    assert june.pools[COMMON].taxable == brl("1000.00")
    assert june.tax_due == brl("150.00")


@pytest.mark.fiscal
def test_withholding_left_in_a_month_offsets_later_months_of_the_same_year() -> None:
    """irrf-001. IRRF não usado no mês abate o imposto dos meses seguintes do ano."""
    march, april = monthly_tax(
        [
            sale(date(2026, 3, 4), ETF, gross="40000.00", profit="0.00", ticker="BOVA11"),
            sale(date(2026, 4, 8), gross="30000.00", profit="1000.00"),
        ]
    )

    assert march.withholding == brl("2.00")
    assert march.withholding_left == brl("2.00")
    assert april.withholding_used == brl("3.50")
    assert april.darf == brl("146.50")


@pytest.mark.fiscal
def test_withholding_left_does_not_cross_the_year() -> None:
    """irrf-002. Saldo de IRRF no fim do ano vai para a declaração, não para janeiro."""
    december, january = monthly_tax(
        [
            sale(date(2026, 12, 2), ETF, gross="40000.00", profit="0.00", ticker="BOVA11"),
            sale(date(2027, 1, 13), gross="30000.00", profit="1000.00"),
        ]
    )

    assert december.withholding_left == brl("2.00")
    assert january.withholding_used == brl("1.50")
    assert january.darf == brl("148.50")


@pytest.mark.fiscal
def test_withholding_of_one_real_or_less_is_waived() -> None:
    """irrf-003. Lei 11.033/2004, art. 2º, § 4º: retenção até R$ 1,00 dispensada."""
    month = only(monthly_tax([sale(date(2026, 2, 3), gross="20000.00", profit="10.00")]))

    assert month.withholding == brl("0")


def test_opening_losses_offset_the_first_gains() -> None:
    month = only(
        monthly_tax(
            [sale(date(2026, 2, 10), gross="30000.00", profit="1000.00")],
            opening_losses={COMMON: brl("500.00")},
        )
    )

    assert month.pools[COMMON].loss_before == brl("500.00")
    assert month.pools[COMMON].loss_used == brl("500.00")
    assert month.tax_due == brl("75.00")


def test_months_with_settlement_dates_are_estimates() -> None:
    """Sale do extrato no começo do mês pode ser de um pregão do mês anterior."""
    february, march = monthly_tax(
        [
            sale(date(2026, 2, 10), gross="30000.00", profit="1000.00"),
            sale(date(2026, 3, 3), gross="30000.00", profit="1000.00", settlement=True),
        ]
    )

    assert march.estimated is True
    assert february.estimated is True
    assert monthly_tax([sale(date(2026, 2, 10), gross="1.00", profit="0")])[0].estimated is False


def test_months_come_in_order_whatever_the_input_order() -> None:
    sales = [
        sale(date(2026, 4, 14), gross="30000.00", profit="5000.00"),
        sale(date(2026, 3, 10), gross="25000.00", profit="-2000.00"),
    ]

    assert [m.month for m in monthly_tax(sales)] == [YearMonth(2026, 3), YearMonth(2026, 4)]


def test_sales_in_other_currencies_are_refused() -> None:
    with pytest.raises(InvalidTransactionError):
        TaxableSale(
            day=date(2026, 1, 5),
            ticker="VOO",
            kind=ETF,
            gross=Money(Decimal("10"), Currency.USD),
            profit=Money(Decimal("1"), Currency.USD),
        )


_amounts = st.decimals(
    min_value=Decimal("-50000"), max_value=Decimal("50000"), places=2, allow_nan=False
)
_sales = st.lists(
    st.builds(
        lambda month, day, kind, gross, profit: sale(
            date(2026, month, day), kind, gross=str(abs(gross)), profit=str(profit)
        ),
        st.integers(1, 12),
        st.integers(1, 28),
        st.sampled_from(list(SaleKind)),
        _amounts,
        _amounts,
    ),
    max_size=25,
)


@given(_sales)
@settings(max_examples=150)
def test_amounts_never_go_negative_and_the_darf_balances(sales: list[TaxableSale]) -> None:
    for month in monthly_tax(sales):
        assert month.tax_due.amount >= 0
        assert month.darf.amount >= 0
        assert month.carried_out.amount >= 0
        for pool in month.pools.values():
            assert pool.loss_after.amount >= 0
            assert pool.taxable.amount >= 0
        owed = month.tax_due - month.withholding_used + month.carried_in
        assert month.darf + month.carried_out == owed


@given(_sales, st.randoms(use_true_random=False))
@settings(max_examples=60)
def test_input_order_does_not_change_the_result(sales: list[TaxableSale], rnd: object) -> None:
    shuffled = list(sales)
    rnd.shuffle(shuffled)  # type: ignore[attr-defined]

    assert monthly_tax(shuffled) == monthly_tax(sales)


@pytest.mark.fiscal
def test_the_one_real_waiver_looks_at_the_whole_month() -> None:
    """irrf-004. Lei 11.033/2004, art. 2º, § 5º: soma do imposto de todas as operações do mês."""
    month = only(
        monthly_tax(
            [
                sale(date(2026, 2, 3), gross="12000.00", profit="10.00"),
                sale(date(2026, 2, 4), gross="12000.00", profit="10.00"),
            ]
        )
    )

    assert month.withholding == brl("1.20")  # 0,60 por dia, mas 1,20 no mês: retido


def test_units_in_an_exempt_month_are_flagged_for_review() -> None:
    """Units (ex.: TAEE11) contam como ações; a Receita não tem posição oficial."""
    unit = TaxableSale(
        day=date(2026, 3, 5),
        ticker="TAEE11",
        kind=STOCK,
        gross=brl("5000.00"),
        profit=brl("300.00"),
        is_unit=True,
    )

    assert only(monthly_tax([unit])).units_exempt is True
    taxed = TaxableSale(
        day=date(2026, 4, 6),
        ticker="TAEE11",
        kind=STOCK,
        gross=brl("25000.00"),
        profit=brl("300.00"),
        is_unit=True,
    )
    assert only(monthly_tax([taxed])).units_exempt is False


@pytest.mark.fiscal
def test_rounding_stays_on_the_safe_side() -> None:
    """darf-003. Sem fonte para o arredondamento (dúvida 16): imposto para cima no meio
    centavo, IRRF (crédito) para baixo e dispensa comparada antes de arredondar."""
    tax = only(monthly_tax([sale(date(2026, 2, 10), gross="30100.00", profit="10.30")]))
    waiver = only(monthly_tax([sale(date(2026, 3, 10), gross="20005.00", profit="0.00")]))

    assert tax.tax_due == brl("1.55")  # 10,30 x 15% = 1,545
    assert tax.withholding == brl("1.50")  # 30.100 x 0,005% = 1,505
    assert waiver.withholding == brl("1.00")  # 1,00025 > 1,00: retido


@pytest.mark.fiscal
def test_withholding_offsets_only_the_common_pool() -> None:
    """irrf-005. O IRRF só abate o imposto das operações comuns (o demonstrativo de FII
    do programa não tem a linha de IR fonte); o que sobra vai para os meses seguintes."""
    month = only(
        monthly_tax(
            [sale(date(2026, 6, 10), FII, gross="40000.00", profit="1000.00", ticker="HGLG11")]
        )
    )

    assert month.tax_due == brl("200.00")
    assert month.withholding == brl("2.00")
    assert month.withholding_used == brl("0")
    assert month.withholding_left == brl("2.00")
    assert month.darf == brl("200.00")


@pytest.mark.fiscal
def test_the_withholding_printed_on_the_note_replaces_the_estimate_of_that_sale() -> None:
    """irrf-006. Lei 11.033/2004, art. 2º, §§ 1º e 7º; Perguntão IRPF 2026, pergunta 706: o
    retido na fonte é a antecipação que se compensa. Venda sem nota segue estimada."""
    month = only(
        monthly_tax(
            [
                sale(date(2026, 6, 10), gross="550.00", profit="10.00", withheld="0.02"),
                sale(date(2026, 6, 11), gross="40000.00", profit="5000.00", ticker="PETR4"),
            ]
        )
    )

    assert month.withholding_noted == brl("0.02")
    assert month.withholding == brl("2.02")  # 0,02 da nota + 2,00 estimado
    assert month.withholding_used == brl("2.02")


@pytest.mark.fiscal
def test_a_note_without_withholding_is_not_estimated_again() -> None:
    """irrf-007. O que a nota diz que reteve é o que há para compensar, mesmo que a soma do
    mês passe da dispensa de R$ 1,00."""
    month = only(
        monthly_tax([sale(date(2026, 6, 10), gross="40000.00", profit="5000.00", withheld="0")])
    )

    assert (month.withholding, month.withholding_noted) == (brl("0"), brl("0"))
    assert month.darf == month.tax_due


@pytest.mark.fiscal
def test_the_waiver_for_sales_without_a_note_still_looks_at_the_whole_month() -> None:
    """irrf-006. A dispensa de R$ 1,00 olha todas as vendas do mês, com e sem nota."""
    waived = only(
        monthly_tax(
            [
                sale(date(2026, 6, 10), gross="550.00", profit="1.00", withheld="0.02"),
                sale(date(2026, 6, 11), gross="9000.00", profit="1.00", ticker="PETR4"),
            ]
        )
    )

    assert waived.withholding == brl("0.02")  # o mês estimado seria 0,47: nada além da nota


@pytest.mark.parametrize(
    ("first", "second", "source"),
    [
        ("0", "0", WithholdingSource.NOTES),
        ("0", None, WithholdingSource.MIXED),
        (None, None, WithholdingSource.ESTIMATED),
    ],
)
def test_the_month_says_where_its_withholding_came_from(
    first: str | None, second: str | None, source: WithholdingSource
) -> None:
    """Uma nota que diz zero continua sendo a origem: zero das notas não é estimativa."""
    month = only(
        monthly_tax(
            [
                sale(date(2026, 6, 10), gross="550.00", profit="1.00", withheld=first),
                sale(date(2026, 6, 11), gross="900.00", profit="1.00", withheld=second),
            ]
        )
    )

    assert month.withholding_source is source


@pytest.mark.fiscal
def test_stock_sales_of_exactly_the_limit_are_exempt_and_one_cent_more_is_not() -> None:
    """acoes-005. Lei 11.033/2004, art. 3º, I: "até R$ 20.000,00" inclui o próprio limite,
    somando todas as vendas de ações do mês; um centavo acima já tributa o mês todo."""
    march, april = monthly_tax(
        [
            sale(date(2026, 3, 9), gross="12000.00", profit="2000.00"),
            sale(date(2026, 3, 23), gross="8000.00", profit="1000.00", ticker="BBAS3"),
            sale(date(2026, 4, 8), gross="12000.00", profit="2000.00"),
            sale(date(2026, 4, 22), gross="8000.01", profit="1000.00", ticker="BBAS3"),
        ]
    )

    assert march.stock_sales == brl("20000.00")
    assert march.stock_exempt is True
    assert march.pools[COMMON].exempt_gain == brl("3000.00")
    assert march.tax_due == brl("0")
    assert march.darf == brl("0")
    assert april.stock_sales == brl("20000.01")
    assert april.stock_exempt is False
    assert april.pools[COMMON].taxable == brl("3000.00")
    assert april.tax_due == brl("450.00")
    assert april.withholding == brl("1.00")  # 1,0000005 > 1,00: retido, para baixo
    assert april.darf == brl("449.00")
    assert april.due_date == date(2026, 5, 29)


@pytest.mark.fiscal
def test_a_december_loss_offsets_the_gain_of_january_but_its_withholding_does_not() -> None:
    """acoes-006. IN RFB 1.585/2015, art. 64; Perguntão 2026, perguntas 710 e 711: o
    prejuízo passa de um ano para o outro, sem prazo. Lei 11.033/2004, art. 2º, § 7º: o
    IRRF que sobra em dezembro vai para a declaração, não para janeiro (irrf-002)."""
    december, january = monthly_tax(
        [
            sale(date(2026, 12, 9), gross="25000.00", profit="-2000.00"),
            sale(date(2027, 1, 13), gross="30000.00", profit="5000.00"),
        ]
    )

    assert december.pools[COMMON].loss_after == brl("2000.00")
    assert december.withholding_left == brl("1.25")
    assert january.pools[COMMON].loss_before == brl("2000.00")
    assert january.pools[COMMON].loss_used == brl("2000.00")
    assert january.pools[COMMON].taxable == brl("3000.00")
    assert january.tax_due == brl("450.00")
    assert january.withholding_used == brl("1.50")  # só o de janeiro
    assert january.darf == brl("448.50")
    assert january.due_date == date(2027, 2, 26)  # 27 e 28/2/2027 caem no fim de semana


@pytest.mark.fiscal
def test_a_loss_from_an_exempt_december_is_still_carried_years_later() -> None:
    """acoes-006 com acoes-004. Prejuízo em mês isento (IN RFB 1.585/2015, art. 59, § 1º)
    continua compensável na virada e sem prazo (Perguntão 2026, pergunta 710)."""
    december, february = monthly_tax(
        [
            sale(date(2025, 12, 15), gross="10000.00", profit="-1000.00"),
            sale(date(2027, 2, 10), gross="30000.00", profit="2000.00"),
        ]
    )

    assert december.stock_exempt is True
    assert december.pools[COMMON].loss_after == brl("1000.00")
    assert february.pools[COMMON].loss_used == brl("1000.00")
    assert february.pools[COMMON].taxable == brl("1000.00")
    assert february.tax_due == brl("150.00")


def test_a_sale_with_part_of_the_cost_missing_leaves_its_month_uncertain() -> None:
    before, month = monthly_tax(
        [
            sale(date(2026, 1, 9), FII, gross="1000.00", profit="100.00"),
            sale(date(2026, 3, 10), FII, gross="1500.00", profit="600.00", missing=True),
        ]
    )

    assert (before.cost_pending, before.uncertain) == (False, False)
    assert (month.cost_pending, month.uncertain) == (True, True)


@pytest.mark.parametrize(
    ("missing", "later", "uncertain"),
    [
        (FII, FII, True),
        (FII, STOCK, False),
        (STOCK, ETF, True),
        (STOCK, FII, False),
    ],
)
def test_the_doubt_follows_the_loss_of_the_same_group(
    missing: SaleKind, later: SaleKind, uncertain: bool
) -> None:
    """O prejuízo que segue pode ser maior do que o app sabe: os meses seguintes do mesmo
    grupo, em qualquer ano, também ficam a conferir."""
    first, last = monthly_tax(
        [
            sale(date(2024, 3, 10), missing, gross="30000.00", profit="900.00", missing=True),
            sale(date(2026, 4, 10), later, gross="30000.00", profit="900.00"),
        ]
    )

    assert first.uncertain is True
    assert (last.cost_pending, last.uncertain) == (False, uncertain)


def test_an_earlier_sale_of_the_asset_is_uncertain_too() -> None:
    """A compra que falta pode ser de antes dela: o preço médio dessa venda também muda."""
    month = only(
        monthly_tax(
            [sale(date(2026, 3, 10), FII, gross="600.00", profit="100.00", may_change=True)]
        )
    )

    assert (month.cost_pending, month.uncertain) == (False, True)


def test_the_month_says_which_losses_may_still_change() -> None:
    january, march, april = monthly_tax(
        [
            sale(date(2026, 1, 9), gross="1000.00", profit="100.00"),
            sale(date(2026, 3, 10), FII, gross="1500.00", profit="600.00", missing=True),
            sale(date(2026, 4, 10), gross="1000.00", profit="100.00"),
        ]
    )

    assert january.doubtful_losses == frozenset()
    assert march.doubtful_losses == {TaxPool.FII}
    # O mês só de ações não fica a conferir, mas o prejuízo de FII que ele leva adiante, sim.
    assert (april.uncertain, april.doubtful_losses) == (False, {TaxPool.FII})


def test_a_stock_sale_with_a_missing_buy_also_leaves_the_day_trade_uncertain() -> None:
    """A compra que falta pode ser do mesmo dia: aí a parte dela é day trade."""
    _, later = monthly_tax(
        [
            sale(date(2026, 3, 10), gross="5500.00", profit="5500.00", missing=True),
            sale(date(2026, 5, 11), gross="9000.00", profit="300.00", day_trade=True),
        ]
    )

    assert later.uncertain is True


def test_a_small_darf_that_comes_from_an_uncertain_month_is_uncertain_too() -> None:
    first, paid, after = monthly_tax(
        [
            sale(date(2026, 3, 10), FII, gross="500.00", profit="40.00", missing=True),
            sale(date(2026, 4, 10), gross="30000.00", profit="900.00"),
            sale(date(2026, 5, 11), gross="30000.00", profit="900.00"),
        ]
    )

    assert first.carried_out == brl("8.00")
    assert (paid.carried_in, paid.uncertain) == (brl("8.00"), True)
    assert after.uncertain is False
