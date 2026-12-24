from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from carteira.adapters.connectors.template_csv import parser
from carteira.adapters.connectors.template_csv.parser import TEMPLATE_HEADER, parse_template_csv
from carteira.domain.ledger import TradeSide
from carteira.domain.money import Currency


def csv(*lines: str, encoding: str = "utf-8") -> bytes:
    return ("\n".join(lines) + "\n").encode(encoding)


def test_parses_brazilian_excel_format() -> None:
    result = parse_template_csv(
        csv(
            "data;ticker;operacao;quantidade;preco;custos;moeda",
            "10/01/2026;itsa4;Compra;100;10,50;4,90;BRL",
        )
    )

    assert result.errors == []
    (trade,) = result.trades
    assert trade.trade_date == date(2026, 1, 10)
    assert trade.ticker == "ITSA4"
    assert trade.side is TradeSide.BUY
    assert trade.quantity == Decimal("100")
    assert trade.unit_price.amount == Decimal("10.50")
    assert trade.fees.amount == Decimal("4.90")
    assert trade.unit_price.currency is Currency.BRL


def test_parses_comma_delimited_iso_format_with_dot_decimals() -> None:
    result = parse_template_csv(
        csv(
            "data,ticker,operacao,quantidade,preco,custos,moeda",
            "2026-02-03,VOO,venda,0.5,520.10,0,USD",
        )
    )

    (trade,) = result.trades
    assert trade.side is TradeSide.SELL
    assert trade.quantity == Decimal("0.5")
    assert trade.unit_price.currency is Currency.USD


def test_short_side_codes_and_optional_columns_use_defaults() -> None:
    result = parse_template_csv(
        csv("data;ticker;operacao;quantidade;preco", "10/01/2026;PETR4;C;10;30")
    )

    (trade,) = result.trades
    assert trade.side is TradeSide.BUY
    assert trade.fees.amount == Decimal(0)
    assert trade.unit_price.currency is Currency.BRL


def test_thousands_separator_in_brazilian_numbers() -> None:
    result = parse_template_csv(
        csv("data;ticker;operacao;quantidade;preco", "10/01/2026;BOVA11;C;1.000;1.234,56")
    )

    (trade,) = result.trades
    assert trade.quantity == Decimal("1000")
    assert trade.unit_price.amount == Decimal("1234.56")


def test_accepts_utf8_bom_and_latin1() -> None:
    header = "data;ticker;operação;quantidade;preço"
    row = "10/01/2026;ITSA4;compra;1;10"

    with_bom = parse_template_csv(b"\xef\xbb\xbf" + csv(header, row))
    latin1 = parse_template_csv(csv(header, row, encoding="latin-1"))

    assert len(with_bom.trades) == 1
    assert len(latin1.trades) == 1


def test_invalid_line_is_reported_and_others_are_kept() -> None:
    result = parse_template_csv(
        csv(
            "data;ticker;operacao;quantidade;preco",
            "10/01/2026;ITSA4;compra;100;10",
            "32/01/2026;ITSA4;compra;100;10",
            "11/01/2026;ITSA4;aluguel;100;10",
            "12/01/2026;ITSA4;compra;-5;10",
            "",
            "13/01/2026;ITSA4;compra;5;10",
        )
    )

    assert len(result.trades) == 2
    assert [error.line for error in result.errors] == [3, 4, 5]
    assert all(error.message for error in result.errors)


def test_missing_required_column_is_a_file_error() -> None:
    result = parse_template_csv(csv("data;ticker;quantidade;preco", "10/01/2026;ITSA4;1;10"))

    assert result.trades == []
    assert result.errors[0].line == 1
    assert "operacao" in result.errors[0].message


def test_empty_file_is_a_file_error() -> None:
    result = parse_template_csv(b"")

    assert result.trades == []
    assert result.errors[0].line == 1


def test_the_broker_column_is_optional_and_kept_as_typed() -> None:
    result = parse_template_csv(
        csv(
            "data;ticker;operacao;quantidade;preco;custos;moeda;corretora",
            "10/01/2026;VOO;compra;1;480;0;USD;avenue",
            "10/01/2026;ITSA4;compra;1;10;0;BRL;XP conjunta",
            "10/01/2026;ITSA4;compra;1;10",
        )
    )

    assert result.errors == []
    assert [trade.institution for trade in result.trades] == ["Avenue", "XP conjunta", None]


@pytest.mark.parametrize("broker", ["Alfa ag 0001 cc 12", "XP 1234567", f"{'A' * 79} 1234567"])
def test_a_broker_with_an_account_number_is_left_out(broker: str) -> None:
    """O número não é gravado nem quando fica depois do corte de 80 caracteres."""
    result = parse_template_csv(
        csv("data;ticker;operacao;quantidade;preco;corretora", f"10/01/2026;ITSA4;C;1;10;{broker}")
    )

    assert result.errors == []
    assert [trade.institution for trade in result.trades] == [None]


def test_row_limit_stops_reading(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(parser, "MAX_ROWS", 2)
    lines = [f"1{day}/01/2026;ITSA4;C;1;10" for day in range(4)]

    result = parse_template_csv(csv("data;ticker;operacao;quantidade;preco", *lines))

    assert len(result.trades) == 2
    assert result.errors[-1].line == 0
    assert "arquivos menores" in result.errors[-1].message


def test_template_header_is_parseable() -> None:
    result = parse_template_csv(csv(TEMPLATE_HEADER))

    assert result.trades == []
    assert result.errors == []


def test_unknown_currency_is_a_line_error() -> None:
    result = parse_template_csv(
        csv("data;ticker;operacao;quantidade;preco;custos;moeda", "10/01/2026;VOO;C;1;10;0;EUR")
    )

    assert result.trades == []
    assert result.errors[0].line == 2


def test_end_to_end_fixture_parses_without_errors() -> None:
    """O CSV sintético dos testes de ponta a ponta (scripts/e2e) continua válido."""
    fixture = (
        Path(__file__).parents[2] / "fixtures" / "template_csv" / "carteira-e2e.csv"
    ).read_bytes()

    result = parse_template_csv(fixture)

    assert result.errors == []
    assert [(t.ticker, t.side, t.quantity) for t in result.trades] == [
        ("ITSA4", TradeSide.BUY, Decimal("1500")),
        ("HGLG11", TradeSide.BUY, Decimal("10")),
        ("ITSA4", TradeSide.SELL, Decimal("1000")),
    ]
