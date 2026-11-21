"""IRPF: códigos de Bens e Direitos e a descrição pronta para copiar."""

from decimal import Decimal

import pytest

from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.tax.irpf import code_for, codes_confirmed, description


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
        "1.500 ações ITSA4, custo médio de R$ 10,15 (custo total de R$ 15.225,75), em 31/12/2025."
    )


def test_description_of_a_single_fii_quota_and_of_a_sold_position() -> None:
    one = description(AssetClass.FIIS, "HGLG11", Decimal("1"), Decimal("160"), 2025)
    sold = description(AssetClass.FIIS, "HGLG11", Decimal("0"), Decimal("0"), 2025)

    assert one.startswith("1 cota HGLG11, custo médio de R$ 160,00")
    assert sold == "HGLG11: posição vendida até 31/12/2025."


def test_fractional_quantities_keep_their_decimals() -> None:
    text = description(AssetClass.ETFS, "BOVA11", Decimal("2.5000000000"), Decimal("250"), 2025)

    assert text.startswith("2,5 cotas BOVA11, custo médio de R$ 100,00")
