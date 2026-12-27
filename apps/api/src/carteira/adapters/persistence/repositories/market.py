"""Índices e histórico de preços (sem dado de pessoa)."""

import logging
from collections.abc import Iterable, Mapping
from datetime import date
from decimal import Decimal

from sqlalchemy import (
    func,
    select,
    text,
    tuple_,
)
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.persistence.db import transaction
from carteira.adapters.persistence.models import (
    IndexRateRow,
    PriceCoverageRow,
    PriceHistoryRow,
)
from carteira.adapters.persistence.repositories.base import INSERT_BATCH_SIZE
from carteira.domain.money import Currency

logger = logging.getLogger(__name__)


class IndexRateRepository:
    """Taxas diárias de índices públicos (referência global, sem `user_id`)."""

    def __init__(self, session: Session) -> None:
        self._session = session

    def rates(self, series: str, start: date, end: date) -> dict[date, Decimal]:
        rows = self._session.execute(
            select(IndexRateRow.rate_date, IndexRateRow.rate).where(
                IndexRateRow.series == series,
                IndexRateRow.rate_date >= start,
                IndexRateRow.rate_date <= end,
            )
        ).all()
        return {row.rate_date: row.rate for row in rows}

    def save(self, series: str, rates: Mapping[date, Decimal]) -> None:
        """Guarda dias novos; dias já guardados não mudam (dado publicado é fechado)."""
        rows = [{"series": series, "rate_date": day, "rate": rate} for day, rate in rates.items()]
        for start in range(0, len(rows), INSERT_BATCH_SIZE):
            self._session.execute(
                insert(IndexRateRow)
                .values(rows[start : start + INSERT_BATCH_SIZE])
                .on_conflict_do_nothing(index_elements=["series", "rate_date"])
            )


class PriceHistoryRepository:
    """Fechamentos públicos por ativo e dia e o intervalo já pedido de cada ativo
    (referência global, sem `user_id`).

    Com `writer`, cada `save` grava numa transação própria e curta (DE-4): o cache é de
    todos, então não fica preso à transação de quem pediu (que segurava o `ON CONFLICT`
    de outra pessoa até o fim do pedido e jogava fora o que veio do provedor se o pedido
    desse erro depois). Falha ao gravar vira aviso: é só cache, e o intervalo não marcado
    é pedido de novo na próxima visita."""

    def __init__(self, session: Session, writer: sessionmaker[Session] | None = None) -> None:
        self._session = session
        self._writer = writer

    def coverages(
        self, keys: Iterable[tuple[str, Currency]]
    ) -> dict[tuple[str, Currency], tuple[date, date]]:
        wanted = sorted({(ticker, currency.value) for ticker, currency in keys})
        if not wanted:
            return {}
        rows = self._session.execute(
            select(
                PriceCoverageRow.ticker,
                PriceCoverageRow.currency,
                PriceCoverageRow.covered_from,
                PriceCoverageRow.covered_until,
            ).where(tuple_(PriceCoverageRow.ticker, PriceCoverageRow.currency).in_(wanted))
        )
        return {
            (row.ticker, Currency(row.currency)): (row.covered_from, row.covered_until)
            for row in rows
        }

    def closes_between(
        self, keys: Iterable[tuple[str, Currency]], start: date, end: date
    ) -> dict[str, dict[date, Decimal]]:
        """Fechamentos de um intervalo (a parte diária da série: todos os dias contam)."""
        wanted = sorted({(ticker, currency.value) for ticker, currency in keys})
        result: dict[str, dict[date, Decimal]] = {ticker: {} for ticker, _ in wanted}
        if not wanted or start > end:
            return result
        rows = self._session.execute(
            select(PriceHistoryRow.ticker, PriceHistoryRow.price_date, PriceHistoryRow.close).where(
                tuple_(PriceHistoryRow.ticker, PriceHistoryRow.currency).in_(wanted),
                PriceHistoryRow.price_date.between(start, end),
            )
        )
        for row in rows:
            result[row.ticker][row.price_date] = row.close
        return result

    def last_closes_at(
        self, keys: Iterable[tuple[str, Currency]], points: Iterable[date], max_stale_days: int
    ) -> dict[str, dict[date, Decimal]]:
        """O último fechamento até cada ponto (de no máximo `max_stale_days` antes), por
        ativo: no máximo uma linha por ponto e ativo, nunca o histórico inteiro (a parte
        semanal da série). `JOIN LATERAL` com `LIMIT 1` pela chave primária."""
        wanted = sorted({(ticker, currency.value) for ticker, currency in keys})
        result: dict[str, dict[date, Decimal]] = {ticker: {} for ticker, _ in wanted}
        days = sorted(set(points))
        if not wanted or not days:
            return result
        rows = self._session.execute(
            text(
                """
                SELECT
                    k.ticker,
                    found.price_date,
                    found.close
                FROM unnest(CAST(:tickers AS VARCHAR[]), CAST(:currencies AS VARCHAR[]))
                    AS k(ticker, currency)
                CROSS JOIN unnest(CAST(:points AS DATE[])) AS p(point)
                JOIN LATERAL (
                    SELECT h.price_date, h.close
                    FROM price_history AS h
                    WHERE h.ticker = k.ticker
                        AND h.currency = k.currency
                        AND h.price_date <= p.point
                        AND h.price_date >= p.point - CAST(:stale AS INTEGER)
                    ORDER BY h.price_date DESC
                    LIMIT 1
                ) AS found ON TRUE
                """
            ),
            {
                "tickers": [ticker for ticker, _ in wanted],
                "currencies": [currency for _, currency in wanted],
                "points": days,
                "stale": max_stale_days,
            },
        )
        for row in rows:
            result[row.ticker][row.price_date] = row.close
        return result

    def last_close_before(
        self, asked: Iterable[tuple[str, Currency, date]], max_stale_days: int
    ) -> dict[str, dict[date, Decimal]]:
        """O último fechamento até cada dia pedido (de no máximo `max_stale_days` antes), na
        chave do dia pedido: uma linha por par (ativo, dia), pela chave primária."""
        wanted = sorted({(ticker, currency.value, day) for ticker, currency, day in asked})
        result: dict[str, dict[date, Decimal]] = {}
        if not wanted:
            return result
        rows = self._session.execute(
            text(
                """
                SELECT
                    k.ticker,
                    k.day,
                    found.close
                FROM unnest(
                    CAST(:tickers AS VARCHAR[]),
                    CAST(:currencies AS VARCHAR[]),
                    CAST(:days AS DATE[])
                ) AS k(ticker, currency, day)
                JOIN LATERAL (
                    SELECT h.close
                    FROM price_history AS h
                    WHERE h.ticker = k.ticker
                        AND h.currency = k.currency
                        AND h.price_date <= k.day
                        AND h.price_date >= k.day - CAST(:stale AS INTEGER)
                    ORDER BY h.price_date DESC
                    LIMIT 1
                ) AS found ON TRUE
                """
            ),
            {
                "tickers": [ticker for ticker, _, _ in wanted],
                "currencies": [currency for _, currency, _ in wanted],
                "days": [day for _, _, day in wanted],
                "stale": max_stale_days,
            },
        )
        for row in rows:
            result.setdefault(row.ticker, {})[row.day] = row.close
        return result

    def save(
        self,
        ticker: str,
        currency: Currency,
        closes: Mapping[date, Decimal],
        covered: tuple[date, date] | None,
    ) -> None:
        """Guarda dias novos (os já guardados não mudam) e, com `covered`, estende o
        intervalo pedido."""
        if self._writer is None:
            _save_closes(self._session, ticker, currency, closes, covered)
            return
        try:
            with transaction(self._writer) as own:
                _save_closes(own, ticker, currency, closes, covered)
        except SQLAlchemyError as exc:
            logger.warning("price cache write skipped: %s", type(exc).__name__)


def _save_closes(
    session: Session,
    ticker: str,
    currency: Currency,
    closes: Mapping[date, Decimal],
    covered: tuple[date, date] | None,
) -> None:
    rows = [
        {"ticker": ticker, "currency": currency.value, "price_date": day, "close": close}
        for day, close in sorted(closes.items())
    ]
    for start in range(0, len(rows), INSERT_BATCH_SIZE):
        session.execute(
            insert(PriceHistoryRow)
            .values(rows[start : start + INSERT_BATCH_SIZE])
            .on_conflict_do_nothing(index_elements=["ticker", "currency", "price_date"])
        )
    if covered is None:
        return
    statement = insert(PriceCoverageRow).values(
        ticker=ticker,
        currency=currency.value,
        covered_from=covered[0],
        covered_until=covered[1],
    )
    table = PriceCoverageRow.__table__.c
    session.execute(
        statement.on_conflict_do_update(
            index_elements=["ticker", "currency"],
            set_={
                "covered_from": func.least(table.covered_from, statement.excluded.covered_from),
                "covered_until": func.greatest(
                    table.covered_until, statement.excluded.covered_until
                ),
                "updated_at": func.now(),
            },
        )
    )
