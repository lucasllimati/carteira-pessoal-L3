"""Líquido estimado na curva (caso rf-001): tributação do cadastro e Tesouro."""

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest

from carteira.application.fixed_income import NO_PREMISES, projection
from carteira.application.holdings import EntryView, HoldingDraft, HoldingView
from carteira.domain.errors import InvalidTransactionError
from carteira.domain.fixed_income import Indexer, IndexKind
from carteira.domain.holdings import HoldingEntry, HoldingEntryKind, summarize_holding
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.tax.fixed_income import TaxRegime

pytestmark = pytest.mark.fiscal

TODAY = date(2026, 11, 16)


def view(
    asset_class: AssetClass, regime: TaxRegime | None, start: date = date(2025, 11, 17)
) -> HoldingView:
    entry = HoldingEntry(start, HoldingEntryKind.DEPOSIT, Money(Decimal("1000.00"), Currency.BRL))
    return HoldingView(
        id=uuid.uuid4(),
        name="Exemplo",
        asset_class=asset_class,
        currency=Currency.BRL,
        institution=None,
        is_emergency_reserve=False,
        imported=False,
        summary=summarize_holding([entry], Currency.BRL),
        entries=(EntryView(uuid.uuid4(), entry, False, datetime(2025, 1, 1, tzinfo=UTC)),),
        maturity_date=date(2028, 1, 3),
        indexer=Indexer(IndexKind.PREFIXED, Decimal("10")),
        tax_regime=regime,
    )


def test_regressive_cdb_gets_the_net_today_and_at_maturity() -> None:
    found = projection(view(AssetClass.RENDA_FIXA, TaxRegime.REGRESSIVE), NO_PREMISES, TODAY)

    assert found is not None
    assert found.value_today is not None
    assert found.net_today is not None
    earned = found.value_today.amount - Decimal("1000.00")
    # 364 dias desde a aplicação: 17,5%.
    assert found.net_today.income_tax == (earned * Decimal("0.175")).quantize(Decimal("0.01"))
    assert found.net_at_maturity is not None
    assert found.at_maturity is not None
    maturity_earned = found.at_maturity.amount - Decimal("1000.00")
    assert found.net_at_maturity.income_tax == (maturity_earned * Decimal("0.15")).quantize(
        Decimal("0.01")
    )


def test_without_a_tax_regime_there_is_no_net() -> None:
    found = projection(view(AssetClass.RENDA_FIXA, None), NO_PREMISES, TODAY)

    assert found is not None
    assert (found.net_today, found.net_at_maturity) == (None, None)


def test_tesouro_uses_the_regressive_table_without_being_told() -> None:
    found = projection(view(AssetClass.TESOURO, None), NO_PREMISES, TODAY)

    assert found is not None
    assert found.net_today is not None
    assert found.net_today.income_tax > 0


def test_exempt_net_equals_gross() -> None:
    found = projection(view(AssetClass.RENDA_FIXA, TaxRegime.EXEMPT), NO_PREMISES, TODAY)

    assert found is not None
    assert found.net_today is not None
    assert found.value_today is not None
    assert found.net_today.net == found.value_today.amount


def test_new_law_keeps_an_application_from_2025_exempt() -> None:
    """Lei 15.588/2026, art. 38: aplicado em 2025, segue isento hoje e no vencimento."""
    found = projection(view(AssetClass.RENDA_FIXA, TaxRegime.FLAT), NO_PREMISES, TODAY)

    assert found is not None
    assert found.net_today is not None
    assert found.net_today.income_tax == 0
    assert found.net_at_maturity is not None
    assert found.net_at_maturity.income_tax == 0


@pytest.mark.parametrize(
    ("asset_class", "currency", "regime"),
    [
        (AssetClass.TESOURO, Currency.BRL, TaxRegime.EXEMPT),
        (AssetClass.FUNDOS, Currency.BRL, TaxRegime.REGRESSIVE),
        (AssetClass.RENDA_FIXA, Currency.USD, TaxRegime.REGRESSIVE),
    ],
)
def test_incoherent_tax_regimes_are_refused(
    asset_class: AssetClass, currency: Currency, regime: TaxRegime
) -> None:
    with pytest.raises(InvalidTransactionError):
        HoldingDraft(
            name="Exemplo",
            asset_class=asset_class,
            currency=currency,
            institution=None,
            is_emergency_reserve=False,
            tax_regime=regime,
        )
