"""Faixas plausíveis de data e código de ativo, valendo para todos os caminhos de entrada."""

from datetime import date
from decimal import Decimal

import pytest

from carteira.domain.errors import InvalidTransactionError
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.ledger import Trade, TradeSide, normalize_ticker
from carteira.domain.money import Currency, Money

BRL = Currency.BRL


def trade(day: date, ticker: str = "ITSA4") -> Trade:
    return Trade(
        day, ticker, TradeSide.BUY, Decimal(1), Money(Decimal(10), BRL), Money(Decimal(0), BRL)
    )


@pytest.mark.parametrize("day", [date(26, 10, 15), date(1969, 12, 31), date(2101, 1, 1)])
def test_trade_date_must_be_plausible(day: date) -> None:
    # "0026-10-15" é o que o navegador gera quando se digita o ano com 2 dígitos.
    with pytest.raises(InvalidTransactionError):
        trade(day)


@pytest.mark.parametrize("day", [date(26, 10, 15), date(9999, 12, 1)])
def test_income_dates_must_be_plausible(day: date) -> None:
    with pytest.raises(InvalidTransactionError):
        IncomeEvent(day, "ITSA4", IncomeKind.DIVIDEND, Money(Decimal(1), BRL))
    with pytest.raises(InvalidTransactionError):
        IncomeEvent(
            date(2026, 1, 5), "ITSA4", IncomeKind.DIVIDEND, Money(Decimal(1), BRL), ex_date=day
        )


@pytest.mark.parametrize("raw", [" itsa4 ", "BRK.B", "BF-B", "B5P211"])
def test_valid_tickers_are_normalized(raw: str) -> None:
    assert normalize_ticker(raw) == raw.strip().upper()


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "PETR 4",  # espaço no meio
        "PETR4" + chr(0x200B),  # caractere invisível
        "ITSA4" + chr(0x202E),  # inversão de direção do texto
        "<b>",
        chr(0xFB03) * 12,  # ligadura "ffi": vira 36 letras em maiúsculas
        "ABCDEFGHIJKLM",  # 13 caracteres
        "".join(chr(0xFF21 + ord(c) - ord("A")) for c in "ITSA"),  # largura total
    ],
)
def test_tickers_must_look_like_a_trading_code(raw: str) -> None:
    with pytest.raises(InvalidTransactionError):
        normalize_ticker(raw)
