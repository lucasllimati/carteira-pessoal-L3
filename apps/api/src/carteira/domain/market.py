"""Dados de mercado: cotação e a porta para obtê-la (implementada em adapters)."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Protocol

from carteira.domain.money import Currency, Money


@dataclass(frozen=True, slots=True)
class Quote:
    """Último preço conhecido de um ativo."""

    ticker: str
    price: Money
    day_change_pct: Decimal | None
    as_of: datetime


class QuoteProvider(Protocol):
    """Porta de cotações. Recebe ticker → moeda da posição; devolve só o que obteve.

    Nunca lança por falha de um ativo: ativos sem cotação simplesmente não aparecem.
    """

    def get_quotes(self, tickers: Mapping[str, Currency]) -> dict[str, Quote]: ...
