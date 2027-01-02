"""Taxas do Tesouro Direto para quem compra hoje (ADR 0063).

`GET /market/treasury-rates?quotes=true`: os títulos à venda no último dia publicado, a taxa de
agora, a do fim do mês passado e a de um ano antes, e as de cada mês dos últimos três anos.

- Só com o opt-in de cotações: baixa o mesmo arquivo público inteiro de sempre (ADR 0020), e
  nada da pessoa sai. Sem ele, ou sem resposta, a lista vem vazia.
- `reference`: o IPCA+ sem juros semestrais de vencimento mais perto de 10 anos, a base do
  preço teto pelo Tesouro.
"""

from datetime import date
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel

from carteira.api.deps import get_treasury_provider, logged_in_user_id, require_web_client
from carteira.domain.calendar import YearMonth
from carteira.domain.fixed_income import (
    TREASURY_LABEL,
    TreasuryBond,
    TreasuryPriceProvider,
)

router = APIRouter(
    prefix="/market",
    tags=["mercado"],
    dependencies=[Depends(require_web_client), Depends(logged_in_user_id)],
)
HISTORY_MONTHS = 36
REFERENCE_YEARS = 10


class RatePointOut(BaseModel):
    date: date
    rate: str


class TreasuryRateOut(BaseModel):
    bond: TreasuryBond
    name: str
    maturity: date
    # % ao ano de quem compra hoje. No Selic, no IPCA+ e no IGP-M, o que vem por cima do índice.
    rate: str
    price: str
    last_month: str | None  # a taxa no fim do mês passado
    last_year: str | None  # a taxa no fim do mesmo mês do ano passado
    history: list[RatePointOut]


class ReferenceOut(BaseModel):
    name: str
    rate: str


class TreasuryRatesOut(BaseModel):
    on_date: date | None
    reference: ReferenceOut | None
    items: list[TreasuryRateOut]


def _name(bond: TreasuryBond, maturity: date) -> str:
    return f"{TREASURY_LABEL[bond]} {maturity.year}"


@router.get("/treasury-rates")
def treasury_rates(
    *,
    provider: Annotated[TreasuryPriceProvider, Depends(get_treasury_provider)],
    quotes: Annotated[bool, Query(description="Baixa o arquivo público inteiro")] = False,
) -> TreasuryRatesOut:
    prices = provider.prices() if quotes else {}
    if not prices:
        return TreasuryRatesOut(on_date=None, reference=None, items=[])
    day = max(price.base_date for price in prices.values())
    month = YearMonth.from_date(day)
    items: list[TreasuryRateOut] = []
    reference: tuple[int, ReferenceOut] | None = None
    for key, price in sorted(prices.items()):
        # Título que saiu de venda fica com o último preço antigo: só vale o do último dia.
        if price.base_date != day or price.purchase_rate is None or price.purchase_price is None:
            continue
        bond, maturity = key
        by_month: dict[YearMonth, tuple[date, Decimal]] = {
            YearMonth.from_date(on): (on, rate) for on, rate in provider.rate_history(key)
        }
        before, year = by_month.get(month.shift(-1)), by_month.get(month.shift(-12))
        rate = f"{price.purchase_rate:.2f}"
        items.append(
            TreasuryRateOut(
                bond=bond,
                name=_name(bond, maturity),
                maturity=maturity,
                rate=rate,
                price=f"{price.purchase_price:.2f}",
                last_month=f"{before[1]:.2f}" if before else None,
                last_year=f"{year[1]:.2f}" if year else None,
                history=[
                    RatePointOut(date=on, rate=f"{value:.2f}")
                    for on, value in sorted(by_month.values())
                    if YearMonth.from_date(on) > month.shift(-HISTORY_MONTHS)
                ],
            )
        )
        if bond is TreasuryBond.IPCA:
            distance = abs((maturity - day).days - 365 * REFERENCE_YEARS)
            if reference is None or distance < reference[0]:
                reference = distance, ReferenceOut(name=_name(bond, maturity), rate=rate)
    return TreasuryRatesOut(on_date=day, reference=reference and reference[1], items=items)
