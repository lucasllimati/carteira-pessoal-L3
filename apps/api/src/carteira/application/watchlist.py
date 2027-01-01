"""Lista de acompanhamento: ativos para comprar no futuro ou para ver se compensam.

- Não precisa ter negociado o ativo; o código segue a mesma validação do ledger.
- Preço teto e P/VP máximo opcionais (o teto, na moeda informada); nota curta
  (texto livre, P2) sem número de conta, agência ou CPF.
- Nota de 1 a 5 opcional: quanto a pessoa quer comprar. É dela, o app não sugere nem calcula.
- Até `MAX_ITEMS` por pessoa. Mudanças vão para a auditoria só com o código do ativo.
- Cotações (opt-in) só levam o código do ativo ao provedor, como nas posições.
"""

import uuid
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal

from carteira.adapters.persistence.repositories import (
    AuditRepository,
    LedgerRepository,
    WatchlistRepository,
)
from carteira.application.holdings import clean_text, looks_like_account
from carteira.domain.errors import DomainError, InvalidTransactionError
from carteira.domain.ledger import normalize_ticker
from carteira.domain.market import Quote
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.metrics import ceiling_gap_pct

MAX_ITEMS = 100
MAX_NOTE = 120
PRIORITIES = range(1, 6)  # 5 = o que mais quer comprar
_PRICE_STEP = Decimal("0.00000001")
_BOOK_STEP = Decimal("0.01")
_MAX_BOOK = Decimal(1000)  # P/VP acima disso não é um limite, é erro de digitação
_MAX_PRICE = Decimal(10) ** 12  # NUMERIC(20, 8)


class WatchItemNotFoundError(DomainError):
    """Ativo fora da lista desta pessoa."""


@dataclass(frozen=True, slots=True)
class WatchItem:
    ticker: str
    currency: Currency
    ceiling: Money | None
    note: str | None
    max_price_to_book: Decimal | None = None
    priority: int | None = None
    quote: Quote | None = None

    @property
    def ceiling_gap_pct(self) -> Decimal | None:
        if self.ceiling is None or self.quote is None:
            return None
        return ceiling_gap_pct(self.ceiling, self.quote.price)


@dataclass(frozen=True, slots=True)
class WatchChange:
    ticker: str
    currency: Currency
    ceiling_price: Decimal | None
    note: str | None
    max_price_to_book: Decimal | None = None
    priority: int | None = None


def list_items(
    repo: WatchlistRepository, user_id: uuid.UUID, quotes: Mapping[str, Quote] | None = None
) -> list[WatchItem]:
    found = quotes or {}
    items: list[WatchItem] = []
    for row in repo.list_rows(user_id):
        currency = Currency(row.currency)
        quote = found.get(row.ticker)
        items.append(
            WatchItem(
                ticker=row.ticker,
                currency=currency,
                ceiling=None if row.ceiling_price is None else Money(row.ceiling_price, currency),
                note=row.note,
                max_price_to_book=row.max_price_to_book,
                priority=row.priority,
                quote=quote if quote is not None and quote.price.currency is currency else None,
            )
        )
    return items


def save_item(
    ledger_repo: LedgerRepository,
    repo: WatchlistRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    change: WatchChange,
) -> WatchItem:
    code = normalize_ticker(change.ticker)
    price = change.ceiling_price
    if price is not None and (
        not price.is_finite() or not 0 < price < _MAX_PRICE or price != price.quantize(_PRICE_STEP)
    ):
        raise InvalidTransactionError("Informe um preço teto positivo, com até 8 casas decimais.")
    book = change.max_price_to_book
    if book is not None and (
        not book.is_finite() or not 0 < book < _MAX_BOOK or book != book.quantize(_BOOK_STEP)
    ):
        raise InvalidTransactionError("Informe um P/VP positivo, com até 2 casas decimais.")
    if change.priority is not None and change.priority not in PRIORITIES:
        raise InvalidTransactionError("A nota vai de 1 a 5.")
    note = clean_text(change.note or "", "Anotação", MAX_NOTE) or None
    if note is not None and looks_like_account(note):
        raise InvalidTransactionError("Não coloque número de conta, agência ou CPF na anotação.")
    ledger_repo.lock_user(user_id)  # o limite não estoura com dois envios ao mesmo tempo
    if not repo.exists(user_id, code) and repo.count(user_id) >= MAX_ITEMS:
        raise InvalidTransactionError(f"A lista aceita até {MAX_ITEMS} ativos.")
    repo.save(
        user_id,
        code,
        currency=change.currency.value,
        ceiling_price=price,
        max_price_to_book=book,
        priority=change.priority,
        note=note,
    )
    audit.record(user_id, "watchlist.saved", code)
    return WatchItem(
        ticker=code,
        currency=change.currency,
        ceiling=None if price is None else Money(price, change.currency),
        note=note,
        max_price_to_book=book,
        priority=change.priority,
    )


def remove_item(
    ledger_repo: LedgerRepository,
    repo: WatchlistRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    ticker: str,
) -> None:
    code = normalize_ticker(ticker)
    ledger_repo.lock_user(user_id)
    if not repo.delete(user_id, code):
        raise WatchItemNotFoundError("Ativo não está na sua lista.")
    audit.record(user_id, "watchlist.removed", code)
