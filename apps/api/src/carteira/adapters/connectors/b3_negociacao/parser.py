"""Leitor do Excel de Negociação da Área do Investidor B3.

A B3 não informa custos (corretagem/emolumentos): os lançamentos entram com custo
zero até existir o leitor de notas de corretagem (ADR 0002). Tickers do mercado
fracionário (`ITSA4F`) são unificados com o lote padrão (`ITSA4`). A coluna "Instituição"
(a corretora) é opcional e só informa: não entra em conta nem na chave do lançamento.

Defesas contra arquivo hostil: o zip é inspecionado antes de abrir (tamanho
descomprimido, taxa de compressão, número de membros), o XML é lido com
`defusedxml` (o openpyxl o usa sozinho quando instalado), linhas e colunas lidas
são limitadas, e qualquer falha de leitura vira um erro genérico de arquivo, sem
repassar trechos do conteúdo.
"""

import io
from collections.abc import Sequence

from openpyxl import load_workbook

from carteira.adapters.connectors.base import (
    INSTITUTION_COLUMN,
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
from carteira.adapters.connectors.xlsx import (
    INVALID_FILE,
    READ_ERRORS,
    is_safe_zip,
    reject_oversized,
    scan_rows,
)
from carteira.domain.errors import DomainError
from carteira.domain.ledger import Trade
from carteira.domain.money import Currency, Money

COLUMNS = {
    "date": "Data do Negócio",
    "side": "Tipo de Movimentação",
    "market": "Mercado",
    "ticker": "Código de Negociação",
    "quantity": "Quantidade",
    "price": "Preço",
}
MAX_ROWS = 50_000
_FRACTIONAL_MARKET = "fracionario"


def parse_b3_negociacao(content: bytes) -> ParseResult:
    result = ParseResult()
    if not is_safe_zip(content):
        result.errors.append(ParseError(0, INVALID_FILE))
        return result
    try:
        _read_workbook(content, result)
    except READ_ERRORS:
        # Falha no meio da leitura: descarta tudo para não mostrar carteira parcial.
        result.trades.clear()
        result.errors[:] = [ParseError(0, INVALID_FILE)]
    return result


def _read_workbook(content: bytes, result: ParseResult) -> None:
    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        sheet = workbook.worksheets[0]
        rows = scan_rows(sheet)
        first = next(rows, ())
        reject_oversized(first)
        header = [normalize_label(str(cell or "")) for cell in first]
        missing = [label for label in COLUMNS.values() if normalize_label(label) not in header]
        if missing:
            result.errors.append(ParseError(1, f"Colunas da B3 ausentes: {', '.join(missing)}."))
            return
        index = {key: header.index(normalize_label(label)) for key, label in COLUMNS.items()}
        if normalize_label(INSTITUTION_COLUMN) in header:
            index["institution"] = header.index(normalize_label(INSTITUTION_COLUMN))
        read = 0
        for line_number, row in enumerate(rows, start=2):
            reject_oversized(row)
            if not any(cell not in (None, "") for cell in row):
                continue
            if read >= MAX_ROWS:
                result.errors.append(
                    ParseError(
                        0,
                        f"Arquivo com mais de {MAX_ROWS} linhas; o restante foi ignorado. "
                        "Baixe da B3 em períodos menores e envie cada arquivo.",
                    )
                )
                return
            read += 1
            try:
                result.trades.append(_to_trade(row, index))
            except (RowError, DomainError) as exc:
                result.errors.append(ParseError(line_number, str(exc)))
    finally:
        workbook.close()


def _to_trade(row: Sequence[object], index: dict[str, int]) -> Trade:
    def cell(key: str) -> object:
        position = index.get(key)
        return row[position] if position is not None and position < len(row) else None

    raw_ticker = str(cell("ticker") or "").strip().upper()
    if _FRACTIONAL_MARKET in normalize_label(str(cell("market") or "")) and raw_ticker.endswith(
        "F"
    ):
        raw_ticker = raw_ticker[:-1]
    price = parse_decimal(cell("price"), decimal_comma=True)
    return Trade(
        trade_date=parse_date(cell("date")),
        ticker=parse_ticker(raw_ticker),
        side=parse_side(cell("side")),
        quantity=parse_decimal(cell("quantity"), decimal_comma=True),
        unit_price=Money(price, Currency.BRL),
        fees=Money.zero(Currency.BRL),
        institution=read_broker(cell("institution")),
    )
