"""Inflação dos preços: a oficial por grupo, a do bolso da pessoa e a da cesta dela (ADR 0061).

- Os pesos da pessoa vêm dos gastos dos 12 meses fechados até o mês do IPCA; basta um mês com
  gasto. São somados no banco: nada é decifrado, e nada sai para o IBGE.
- Cesta: até `MAX_PRICES` anotações. O mesmo produto no mesmo dia troca o preço; a quantidade
  que vale é a da última anotação.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from itertools import groupby

from carteira.adapters.persistence.basket import BasketRepository
from carteira.adapters.persistence.models import BasketPriceRow
from carteira.adapters.persistence.repositories import AuditRepository, LedgerRepository
from carteira.application.finance import summary
from carteira.application.finance.accounts import list_categories
from carteira.application.finance.context import Finance
from carteira.application.holdings import clean_text, looks_like_account
from carteira.application.limits import require_room
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError, InvalidTransactionError
from carteira.domain.finance.price_inflation import (
    BasketItem,
    BasketPoint,
    GroupPriceProvider,
    OfficialPrices,
    OwnPrices,
    PriceGroup,
    basket_index,
    group_of,
    own_prices,
)

WINDOW = 12
MAX_PRICES = 5000
MAX_ITEM = 60


@dataclass(frozen=True, slots=True)
class PriceView:
    official: OfficialPrices | None
    own: OwnPrices | None
    months: int  # meses com gasto que entraram no peso
    categories: Mapping[PriceGroup, list[str]]  # do maior gasto ao menor


def price_view(fin: Finance, provider: GroupPriceProvider | None) -> PriceView:
    official = provider.latest() if provider is not None else None
    if official is None:
        return PriceView(None, None, 0, {})
    months = [official.month.shift(offset) for offset in range(1 - WINDOW, 1)]
    table = summary.spending_by_month(fin, months)
    names = {view.id: view.name for view in list_categories(fin)}
    spent: dict[PriceGroup, Decimal] = {}
    categories: dict[PriceGroup, list[str]] = {}
    for key, values in sorted(table.items(), key=lambda row: -sum(row[1], Decimal(0))):
        total = sum(values, Decimal(0))
        if total <= 0:
            continue
        name = None if key is None else names.get(key)
        group = group_of(name)
        spent[group] = spent.get(group, Decimal(0)) + total
        categories.setdefault(group, []).append(name or "Sem categoria")
    used = sum(1 for i in range(WINDOW) if any(values[i] > 0 for values in table.values()))
    return PriceView(official, own_prices(spent, official.groups), used, categories)


class BasketPriceNotFoundError(DomainError):
    """Preço que a pessoa não anotou."""


@dataclass(frozen=True, slots=True)
class Basket:
    repo: BasketRepository
    ledger: LedgerRepository
    audit: AuditRepository
    user_id: uuid.UUID


@dataclass(frozen=True, slots=True)
class BasketView:
    items: list[tuple[str, Decimal, Sequence[BasketPriceRow]]]  # nome, quantidade e preços
    points: list[BasketPoint]


def read_basket(ctx: Basket, today: date) -> BasketView:
    items: list[tuple[str, Decimal, Sequence[BasketPriceRow]]] = []
    for name, group in groupby(ctx.repo.list_for(ctx.user_id), key=lambda row: row.item):
        rows = list(group)
        items.append((name, rows[-1].quantity, rows))
    return BasketView(
        items,
        basket_index(
            [
                BasketItem(name, quantity, [(row.on_date, row.price) for row in rows])
                for name, quantity, rows in items
            ],
            YearMonth.from_date(today),
        ),
    )


def save_price(
    ctx: Basket, item: str, on_date: date, *, price: Decimal, quantity: Decimal, today: date
) -> None:
    name = clean_text(item, "Produto", MAX_ITEM)
    if not name:
        raise InvalidTransactionError("Escreva o nome do produto.")
    if looks_like_account(name):
        raise InvalidTransactionError("Escreva só o produto, sem número de conta ou documento.")
    if on_date > today:
        raise InvalidTransactionError("A data do preço não pode estar no futuro.")
    ctx.ledger.lock_user(ctx.user_id)
    rows = ctx.repo.list_for(ctx.user_id)
    # O nome já usado vale como está gravado: "arroz" não vira outro produto.
    known = next((r.item for r in rows if r.item.casefold() == name.casefold()), name)
    same = next((r for r in rows if r.item == known and r.on_date == on_date), None)
    if same is not None:
        same.price, same.quantity = price, quantity
    else:
        require_room(len(rows), 1, MAX_PRICES)
        ctx.repo.add(
            BasketPriceRow(
                user_id=ctx.user_id, item=known, on_date=on_date, price=price, quantity=quantity
            )
        )
    ctx.audit.record(ctx.user_id, "basket.saved", "preço da cesta")


def delete_price(ctx: Basket, row_id: uuid.UUID) -> None:
    if not ctx.repo.delete(ctx.user_id, row_id):
        raise BasketPriceNotFoundError("Preço não encontrado.")
    ctx.audit.record(ctx.user_id, "basket.deleted", "preço da cesta")
