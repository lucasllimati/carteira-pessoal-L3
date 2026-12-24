"""Leitor do modelo CSV de lançamentos.

Aceita o formato do Excel brasileiro (`;`, vírgula decimal, DD/MM/AAAA) e o
internacional (`,`, ponto decimal, AAAA-MM-DD). Colunas obrigatórias: data, ticker,
operacao, quantidade, preco; opcionais: custos (padrão 0), moeda (padrão BRL) e corretora.
"""

import csv
import io

from carteira.adapters.connectors.base import (
    ParseError,
    ParseResult,
    RowError,
    normalize_label,
    parse_date,
    parse_decimal,
    parse_side,
    parse_ticker,
    read_broker,
)
from carteira.domain.errors import DomainError
from carteira.domain.ledger import Trade
from carteira.domain.money import Currency, Money

TEMPLATE_HEADER = "data;ticker;operacao;quantidade;preco;custos;moeda;corretora"
REQUIRED_COLUMNS = ("data", "ticker", "operacao", "quantidade", "preco")
MAX_ROWS = 50_000  # como nos arquivos da B3


def parse_template_csv(content: bytes) -> ParseResult:
    result = ParseResult()
    text = decode_text(content)
    lines = text.splitlines()
    if not lines or not lines[0].strip():
        result.errors.append(ParseError(1, "Arquivo vazio ou sem cabeçalho."))
        return result

    delimiter = ";" if lines[0].count(";") >= lines[0].count(",") else ","
    try:
        return _parse_rows(text, delimiter, result)
    except csv.Error:
        # Ex.: campo acima do limite do módulo csv. Mensagem genérica: nada do conteúdo.
        result.trades.clear()
        result.errors[:] = [ParseError(0, "Arquivo CSV inválido ou com campos grandes demais.")]
        return result


def _parse_rows(text: str, delimiter: str, result: ParseResult) -> ParseResult:
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    header = [normalize_label(cell) for cell in next(reader)]
    missing = [column for column in REQUIRED_COLUMNS if column not in header]
    if missing:
        result.errors.append(ParseError(1, f"Colunas obrigatórias ausentes: {', '.join(missing)}."))
        return result
    index = {name: position for position, name in enumerate(header)}

    read = 0
    for line_number, row in enumerate(reader, start=2):
        if not any(cell.strip() for cell in row):
            continue
        if read >= MAX_ROWS:
            message = (
                f"Arquivo com mais de {MAX_ROWS} linhas; o restante foi ignorado. "
                "Divida em arquivos menores e envie cada um."
            )
            result.errors.append(ParseError(0, message))
            break
        read += 1
        try:
            result.trades.append(_to_trade(row, index, decimal_comma=delimiter == ";"))
        except (RowError, DomainError) as exc:
            result.errors.append(ParseError(line_number, str(exc)))
    return result


def decode_text(content: bytes) -> str:
    try:
        return content.decode("utf-8-sig")
    except UnicodeDecodeError:
        return content.decode("latin-1")


def _cell(row: list[str], index: dict[str, int], name: str, default: str = "") -> str:
    position = index.get(name)
    if position is None or position >= len(row):
        return default
    return row[position].strip() or default


def _to_trade(row: list[str], index: dict[str, int], *, decimal_comma: bool) -> Trade:
    try:
        currency = Currency(_cell(row, index, "moeda", "BRL").upper())
    except ValueError:
        raise RowError("Moeda deve ser BRL ou USD.") from None
    return Trade(
        trade_date=parse_date(_cell(row, index, "data")),
        ticker=parse_ticker(_cell(row, index, "ticker")),
        side=parse_side(_cell(row, index, "operacao")),
        quantity=parse_decimal(_cell(row, index, "quantidade"), decimal_comma=decimal_comma),
        unit_price=Money(
            parse_decimal(_cell(row, index, "preco"), decimal_comma=decimal_comma), currency
        ),
        fees=Money(
            parse_decimal(_cell(row, index, "custos", "0"), decimal_comma=decimal_comma), currency
        ),
        institution=read_broker(_cell(row, index, "corretora"), typed=True),
    )
