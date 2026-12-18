"""Bruto de um provento corrigido: o formulário manda; os outros caminhos guardam o retido."""

from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.models import IncomeEventRow
from carteira.adapters.persistence.repositories import kept_gross
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import Currency, Money


def row(amount: str, gross: str | None, currency: str = "USD") -> IncomeEventRow:
    return IncomeEventRow(
        amount=Decimal(amount),
        gross_amount=None if gross is None else Decimal(gross),
        currency=currency,
    )


def event(amount: str, gross: str | None = None, currency: Currency = Currency.USD) -> IncomeEvent:
    return IncomeEvent(
        date(2025, 6, 16),
        "VOO",
        IncomeKind.DIVIDEND,
        Money(Decimal(amount), currency),
        gross=None if gross is None else Money(Decimal(gross), currency),
    )


def test_the_form_sends_what_it_means() -> None:
    assert kept_gross(row("7", "10"), event("8", "11"), typed=True) == Decimal(11)
    assert kept_gross(row("7", "10"), event("8"), typed=True) is None


def test_other_paths_keep_the_tax_withheld_not_the_gross() -> None:
    # Retido de US$ 3 continua US$ 3 quando a planilha muda o recebido de 7 para 5.
    assert kept_gross(row("7", "10"), event("5"), typed=False) == Decimal(8)


def test_nothing_to_keep_without_gross_or_in_another_currency() -> None:
    assert kept_gross(row("7", None), event("5"), typed=False) is None
    assert kept_gross(row("7", "10"), event("5", currency=Currency.BRL), typed=False) is None
