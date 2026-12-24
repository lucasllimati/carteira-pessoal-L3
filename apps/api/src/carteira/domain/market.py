"""Dados de mercado: cotação e a porta para obtê-la (implementada em adapters)."""

from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from fractions import Fraction
from typing import Protocol

from carteira.domain.money import Currency, Money


@dataclass(frozen=True, slots=True)
class Quote:
    """Último preço conhecido de um ativo."""

    ticker: str
    price: Money
    day_change_pct: Decimal | None
    as_of: datetime
    # Nome público do ativo, só para mostrar ao lado do código.
    name: str | None = None


class QuoteProvider(Protocol):
    """Porta de cotações. Recebe ticker → moeda da posição; devolve só o que obteve.

    Nunca lança por falha de um ativo: ativos sem cotação simplesmente não aparecem.
    """

    def get_quotes(self, tickers: Mapping[str, Currency]) -> dict[str, Quote]: ...


class MarketIndicatorProvider(Protocol):
    """Porta dos indicadores do mercado (câmbio, índices, commodities, cripto).

    Recebe símbolo do provedor → moeda esperada (lista fixa do servidor, nunca da
    requisição) e devolve as cotações obtidas, chaveadas pelo símbolo pedido.
    Símbolo sem cotação simplesmente não aparece. Nunca lança.
    """

    def get_symbols(self, symbols: Mapping[str, Currency]) -> dict[str, Quote]: ...


class PriceHistoryProvider(Protocol):
    """Porta de fechamentos diários: ticker → (moeda, de, até), inclusive.

    Devolve, por ticker pedido, os fechamentos **sem ajuste de desdobramento** (preço
    da época) ou `None` quando o pedido falhou (rede, resposta inválida): quem chama
    não marca como buscado. Resposta válida sem preços é `{}`. Nunca lança.
    """

    def daily_closes(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, dict[date, Decimal] | None]: ...


class DividendHistoryProvider(Protocol):
    """Porta de proventos por ação: ticker → (moeda, de, até), inclusive.

    Devolve, por ticker, os pares (data-ex, valor por ação da época, sem ajuste de
    desdobramento) em ordem, ou `None` quando o pedido falhou. Resposta válida sem
    proventos é `[]`. Nunca lança. Só o ticker sai da máquina.
    """

    def dividends(
        self, requests: Mapping[str, tuple[Currency, date, date]]
    ) -> dict[str, list[tuple[date, Decimal]] | None]: ...


class PaymentDateProvider(Protocol):
    """Porta do dia do pagamento: ativos dos EUA e desde quando. Devolve, por ativo, data-ex →
    pagamento; o que o provedor não sabe (ou não respondeu) não aparece. Nunca lança."""

    def payment_dates(
        self, tickers: Collection[str], since: date
    ) -> dict[str, dict[date, date]]: ...


class SplitHistoryProvider(Protocol):
    """Porta de desdobramentos: ticker → moeda. Devolve, por ticker, os pares (data-ex, ações
    novas por ação antiga) em ordem, ou `None` quando o pedido falhou. Nunca lança.

    Sem datas de propósito: pedir "desde a primeira compra" contaria a terceiros quando a
    pessoa começou. O histórico vem inteiro, igual para todo mundo.
    """

    def splits(
        self, assets: Mapping[str, Currency]
    ) -> dict[str, list[tuple[date, Fraction]] | None]: ...


class UsdRateProvider(Protocol):
    """PTAX de venda (reais por dólar) por dia publicado; vazio quando não há dado."""

    def usd_sell(self, start: date, end: date) -> Mapping[date, Decimal]: ...


class UsdBuyRateProvider(Protocol):
    """PTAX de compra (reais por dólar) por dia publicado; vazio quando não há dado."""

    def usd_buy(self, start: date, end: date) -> Mapping[date, Decimal]: ...
