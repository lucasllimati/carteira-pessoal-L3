"""Regras versionadas: vigência pela data do fato gerador e fontes."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.tax.rules import (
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
