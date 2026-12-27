"""De onde resgatar primeiro (caso rf-003): a fila, a parte de cada um e a próxima queda."""

import uuid
from dataclasses import replace
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal

import pytest

from carteira.application.fixed_income import NO_PREMISES
from carteira.application.holdings import EntryView, HoldingView
from carteira.application.redeem_order import Missing, RedeemOrder, redeem_order
from carteira.domain.holdings import HoldingEntry, HoldingEntryKind, summarize_holding
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.tax.fixed_income import TaxRegime

pytestmark = pytest.mark.fiscal

TODAY = date(2027, 3, 1)
D = Decimal


def view(
    name: str, days: int, value: str, regime: TaxRegime | None, *, reserve: bool = False
) -> HoldingView:
    """R$ 1.000,00 aplicados há `days` dias e `value` de saldo hoje."""

    def entry(day: date, kind: HoldingEntryKind, amount: str) -> HoldingEntry:
        return HoldingEntry(day, kind, Money(D(amount), Currency.BRL))

    entries = [
        entry(TODAY - timedelta(days=days), HoldingEntryKind.DEPOSIT, "1000.00"),
        entry(TODAY, HoldingEntryKind.BALANCE, value),
    ]
    moment = datetime(2025, 1, 1, tzinfo=UTC)
    return HoldingView(
        id=uuid.uuid4(),
        name=name,
        asset_class=AssetClass.RENDA_FIXA,
        currency=Currency.BRL,
        institution=None,
        is_emergency_reserve=reserve,
        imported=False,
        summary=summarize_holding(entries, Currency.BRL),
        entries=tuple(EntryView(uuid.uuid4(), e, False, moment) for e in entries),
        tax_regime=regime,
    )


def order(*views: HoldingView, amount: str | None = None) -> RedeemOrder:
    return redeem_order(views, NO_PREMISES, {}, TODAY, None if amount is None else D(amount))


NEW = view("CDB novo", 170, "1100.00", TaxRegime.REGRESSIVE)
OLD = view("CDB antigo", 800, "1100.00", TaxRegime.REGRESSIVE)
LCI = view("LCI", 100, "1100.00", TaxRegime.EXEMPT)


def test_the_smallest_tax_comes_first_and_the_reserve_last() -> None:
    """Sobre R$ 100 de rendimento em R$ 1.100: LCI 0; 15% = R$ 15; 22,5% = R$ 22,50."""
    reserve = view("Reserva", 100, "1100.00", TaxRegime.EXEMPT, reserve=True)
    found = order(NEW, reserve, OLD, LCI)

    assert [(i.name, i.estimate.income_tax) for i in found.items] == [
        ("LCI", D("0.00")),
        ("CDB antigo", D("15.00")),
        ("CDB novo", D("22.50")),
        ("Reserva", D("0.00")),
    ]
    assert f"{found.items[1].tax_pct:.4f}" == "1.3636"  # 15 / 1.100


def test_the_amount_is_taken_in_order_and_the_last_one_in_part() -> None:
    """R$ 1.642,50 líquidos: os R$ 1.100 da LCI e metade do CDB antigo (líquido 1.085)."""
    found = order(NEW, OLD, LCI, amount="1642.50")

    lci, old, new = found.items
    assert lci.take == lci.estimate
    assert old.take is not None
    assert (old.take.gross, old.take.income_tax, old.take.net) == (
        D("550.00"),
        D("7.50"),
        D("542.50"),
    )
    assert new.take is None
    assert found.missing == 0


def test_what_is_missing_is_said() -> None:
    assert order(LCI, amount="1500.00").missing == D("400.00")


def test_next_drop_is_the_first_day_with_less_tax() -> None:
    """Aplicado há 170 dias: no 181º a alíquota vai de 22,5% para 20% (R$ 2,50 a menos)."""
    found = order(NEW, OLD, LCI)
    by_name = {item.name: item.next_drop for item in found.items}

    assert by_name["LCI"] is None
    assert by_name["CDB antigo"] is None
    drop = by_name["CDB novo"]
    assert drop is not None
    assert (drop.day, drop.saving) == (TODAY + timedelta(days=11), D("2.50"))


def test_iof_ends_on_the_30th_day() -> None:
    """20 dias: IOF de 33% e IR de 22,5% sobre o resto; no 30º dia sobra só o IR."""
    [item] = order(view("CDB", 20, "1010.00", TaxRegime.REGRESSIVE)).items

    assert (item.estimate.iof, item.estimate.income_tax) == (D("3.30"), D("1.51"))
    assert item.next_drop is not None
    assert (item.next_drop.day, item.next_drop.saving) == (TODAY + timedelta(days=10), D("2.56"))


def test_without_a_known_tax_it_stays_out() -> None:
    closed = view("Zerado", 10, "0.00", TaxRegime.EXEMPT)
    other = replace(LCI, asset_class=AssetClass.FUNDOS)
    found = order(view("CDB sem regra", 100, "1100.00", None), closed, other)

    assert found.items == []
    assert [(u.name, u.reason) for u in found.unknown] == [("CDB sem regra", Missing.TAX)]


def test_taxed_without_a_known_yield_stays_out() -> None:
    """Só o aporte, sem saldo nem taxa: não dá para dizer que não há imposto."""

    def only_deposit(source: HoldingView) -> HoldingView:
        entries = source.entries[:1]
        summary = summarize_holding([e.entry for e in entries], Currency.BRL)
        return replace(source, entries=entries, summary=summary)

    found = order(only_deposit(OLD), only_deposit(LCI))

    assert [i.name for i in found.items] == ["LCI"]  # isento: o rendimento não muda nada
    assert [(u.name, u.reason) for u in found.unknown] == [("CDB antigo", Missing.BALANCE)]
