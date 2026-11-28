"""Regras versionadas: vigência pela data do fato gerador e fontes."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.tax.rules import (
    JCP_WITHHOLDING,
    RATES,
    STOCK_EXEMPTION_LIMIT,
    LegalSource,
    NoRuleInForceError,
    TaxPool,
    Versioned,
    in_force,
    sources_in_force,
)

SOURCE = LegalSource("Lei de teste", "https://www.planalto.gov.br/")


def test_the_version_in_force_on_the_day_wins() -> None:
    versions = (
        Versioned(Decimal("0.15"), date(2005, 1, 1), date(2026, 12, 31), (SOURCE,)),
        Versioned(Decimal("0.175"), date(2027, 1, 1), None, (SOURCE,)),
    )

    assert in_force(versions, date(2026, 12, 31)) == Decimal("0.15")
    assert in_force(versions, date(2027, 1, 1)) == Decimal("0.175")


def test_no_version_means_no_rule_never_a_guess() -> None:
    with pytest.raises(NoRuleInForceError):
        in_force(STOCK_EXEMPTION_LIMIT, date(2004, 12, 31))


def test_current_rates_and_limit() -> None:
    day = date(2026, 11, 20)

    assert in_force(RATES[TaxPool.COMMON], day) == Decimal("0.15")
    assert in_force(RATES[TaxPool.FII], day) == Decimal("0.20")
    assert in_force(STOCK_EXEMPTION_LIMIT, day) == Decimal("20000.00")


def test_every_rule_in_force_cites_an_official_source() -> None:
    sources = sources_in_force(date(2026, 11, 20))

    assert sources
    assert len(sources) == len(set(sources))
    for source in sources:
        assert source.url.startswith(
            (
                "https://www.planalto.gov.br/",
                "https://normas.receita.fazenda.gov.br/",
                "https://www.gov.br/receitafederal/",
            )
        )


def test_monthly_rules_start_in_2005() -> None:
    from carteira.domain.tax.rules import monthly_rules_cover  # noqa: PLC0415

    assert monthly_rules_cover(date(2005, 1, 3)) is True
    assert monthly_rules_cover(date(2004, 12, 30)) is False


@pytest.mark.fiscal
def test_jcp_withholding_is_15_until_2025_and_17_5_from_2026() -> None:
    """Caso docs/fiscal/casos/jcp-001-irrf.md. Fonte: Lei 9.249/1995, art. 9º, § 2º
    (15%); LC 224/2025 alterou o § 2º para 17,5% com efeitos desde 1º/1/2026."""
    assert in_force(JCP_WITHHOLDING, date(1996, 1, 1)) == Decimal("0.15")
    assert in_force(JCP_WITHHOLDING, date(2025, 12, 31)) == Decimal("0.15")
    assert in_force(JCP_WITHHOLDING, date(2026, 1, 1)) == Decimal("0.175")
    sources = [s.citation for v in JCP_WITHHOLDING for s in v.sources]
    assert any("9.249/1995" in citation for citation in sources)
    assert any("224/2025" in citation for citation in sources)


@pytest.mark.fiscal
def test_jcp_withholding_has_no_rule_before_1996() -> None:
    with pytest.raises(NoRuleInForceError):
        in_force(JCP_WITHHOLDING, date(1995, 12, 31))
