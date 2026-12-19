"""IRPF: códigos de Bens e Direitos e a descrição pronta para copiar."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.tax.irpf import (
    code_for,
    codes_confirmed,
    description,
    foreign_description,
    jcp_credit_day,
    same_year_description,
)


@pytest.mark.fiscal
@pytest.mark.parametrize(
    ("asset_class", "code"),
    [
        (AssetClass.ACOES, "03.01"),
        (AssetClass.BDRS, "04.04"),
        (AssetClass.FIIS, "07.03"),
        (AssetClass.ETFS, "07.06"),
    ],
)
def test_assets_traded_in_brazil_use_the_2026_program_codes(
    asset_class: AssetClass, code: str
) -> None:
    """irpf-001. Ajuda do programa IRPF 2026, tabela de códigos de Bens e Direitos."""
    found = code_for(asset_class, 2025)

    assert found is not None
    assert str(found) == code


def test_classes_without_a_ledger_code_have_none() -> None:
    assert code_for(AssetClass.RENDA_FIXA, 2025) is None
    assert code_for(AssetClass.STOCKS, 2025) is None


def test_next_years_reuse_the_table_but_say_it_is_not_confirmed() -> None:
    assert codes_confirmed(2025) is True
    assert codes_confirmed(2026) is False
    assert str(code_for(AssetClass.ACOES, 2026)) == "03.01"


def test_years_before_the_checked_table_have_no_code() -> None:
    """As tabelas mudaram em 2024 e 2025: sem conferir, nenhum código."""
    assert codes_confirmed(2024) is False
    assert code_for(AssetClass.ETFS, 2024) is None


@pytest.mark.fiscal
def test_description_uses_quantity_and_average_cost() -> None:
    """irpf-002. Lei 9.250/1995, art. 25, § 2º: bens pelo valor de aquisição."""
    text = description(AssetClass.ACOES, "ITSA4", Decimal("1500"), Decimal("15225.75"), 2025)

    assert text == (
        "1.500 ações ITSA4, custo médio de R$ 10,1505 (custo total de R$ 15.225,75), em 31/12/2025."
    )


def test_description_of_a_single_fii_quota_and_of_a_sold_position() -> None:
    one = description(AssetClass.FIIS, "HGLG11", Decimal("1"), Decimal("160"), 2025)
    sold = description(AssetClass.FIIS, "HGLG11", Decimal("0"), Decimal("0"), 2025)

    assert one.startswith("1 cota HGLG11, custo médio de R$ 160,00")
    assert sold == "HGLG11: posição vendida até 31/12/2025."


def test_fractional_quantities_keep_their_decimals() -> None:
    text = description(AssetClass.ETFS, "BOVA11", Decimal("2.5000000000"), Decimal("250"), 2025)

    assert text.startswith("2,5 cotas BOVA11, custo médio de R$ 100,00")


@pytest.mark.fiscal
def test_fixed_income_etf_uses_its_own_code() -> None:
    """etf-002. Ajuda IRPF 2026, grupo 07: 08 = ETF de renda fixa (Lei 13.043/2014)."""
    found = code_for(AssetClass.ETFS, 2025, fixed_income_etf=True)

    assert str(found) == "07.08"


@pytest.mark.fiscal
def test_bought_and_sold_in_the_same_year_is_declared_with_dates_and_values() -> None:
    """irpf-004. Lei 9.250/1995, art. 25, caput: bens adquiridos e alienados no mesmo ano;
    Ajuda IRPF 2026: situações em branco, datas e valores na discriminação."""
    text = same_year_description(
        AssetClass.ACOES,
        "BBAS3",
        bought=(Decimal("100"), Decimal("2500.00")),
        sold=(Decimal("100"), Decimal("2400.00")),
        first=date(2025, 7, 15),
        last=date(2025, 7, 16),
        year=2025,
    )

    assert text == (
        "Adquiridas e alienadas em 2025: 100 ações BBAS3 compradas por R$ 2.500,00 e "
        "vendidas por R$ 2.400,00, de 15/07/2025 a 16/07/2025."
    )


def test_average_cost_keeps_up_to_four_decimals() -> None:
    text = description(AssetClass.ACOES, "ITSA4", Decimal("500"), Decimal("5002.50"), 2025)

    assert "custo médio de R$ 10,005 (custo total de R$ 5.002,50)" in text


@pytest.mark.fiscal
def test_foreign_description_has_dollars_reais_and_the_country() -> None:
    """exterior-002: custo em dólar e em reais, país e a regra da conversão."""
    text = foreign_description(
        AssetClass.STOCKS, "AAPL", Decimal(6), Decimal("610.50"), Decimal("3107.50"), 2025
    )

    assert text == (
        "6 ações AAPL, negociadas nos Estados Unidos, custo total de US$ 610,50 "
        "(R$ 3.107,50, cada compra convertida pela PTAX de venda do dia), em 31/12/2025."
    )
    etf = foreign_description(
        AssetClass.ETFS_EXTERIOR, "VOO", Decimal(1), Decimal("400"), Decimal("2000"), 2025
    )
    assert etf.startswith("1 cota VOO,")
    assert (
        foreign_description(AssetClass.REITS, "O", Decimal(0), Decimal(0), Decimal(0), 2025)
        == "O: posição vendida até 31/12/2025."
    )


@pytest.mark.fiscal
def test_jcp_goes_by_the_credit_day_when_the_approval_is_known() -> None:
    """jcp-002 (dúvida 18): aprovado em dezembro e pago em janeiro conta no ano do crédito."""
    assert jcp_credit_day(date(2026, 1, 15), date(2025, 12, 20)) == date(2025, 12, 20)
    assert jcp_credit_day(date(2026, 1, 15), None) == date(2026, 1, 15)
    # aprovação depois do pagamento não faz sentido: fica o pagamento
    assert jcp_credit_day(date(2026, 1, 15), date(2026, 2, 1)) == date(2026, 1, 15)
