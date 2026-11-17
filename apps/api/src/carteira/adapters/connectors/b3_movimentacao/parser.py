"""Leitor do Excel de Movimentação da Área do Investidor B3: só os proventos.

Do extrato entram as linhas de **crédito** de dividendos, juros sobre capital próprio
e rendimentos (inclusive as variantes "- Transferido"), com o valor creditado
("Valor da Operação"), a data e a quantidade. Todo o resto (liquidações de compra e
venda, desdobramentos, bonificações, leilões de fração, empréstimos, renda fixa
sem código de negociação) é ignorado: compras e vendas vêm do Excel de Negociação,
e lê-las daqui duplicaria a carteira.

Mesmas defesas do leitor de Negociação (`xlsx.py`): zip inspecionado, `defusedxml`,
linhas e colunas limitadas e erro genérico de arquivo.
"""

import io
import re
from collections.abc import Sequence
from decimal import Decimal

from openpyxl import load_workbook

from carteira.adapters.connectors.base import (
    ParseError,
    ParseResult,
    RowError,
    normalize_label,
    parse_date,
    parse_decimal,
)
from carteira.adapters.connectors.xlsx import (
    INVALID_FILE,
    READ_ERRORS,
    is_safe_zip,
    reject_oversized,
    scan_rows,
)
from carteira.domain.errors import DomainError
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import Currency, Money

COLUMNS = {
    "direction": "Entrada/Saída",
    "date": "Data",
    "movement": "Movimentação",
    "product": "Produto",
    "quantity": "Quantidade",
    "value": "Valor da Operação",
}
MAX_ROWS = 50_000
_CREDIT = "credito"
# Prefixos (normalizados) das movimentações que são proventos.
_INCOME_PREFIXES = (
    ("juros sobre capital proprio", IncomeKind.JCP),
    ("dividendo", IncomeKind.DIVIDEND),
    ("rendimento", IncomeKind.FII_INCOME),
)
_B3_CODE = re.compile(r"[A-Z0-9]{4}[0-9]{1,2}")  # só dígitos ASCII
_EMPTY = {"", "-"}
_CENT = Decimal("0.01")


def parse_b3_movimentacao(content: bytes) -> ParseResult:
    result = ParseResult()
    if not is_safe_zip(content):
        result.errors.append(ParseError(0, INVALID_FILE))
        return result
    try:
        _read_workbook(content, result)
    except READ_ERRORS:
        # Falha no meio da leitura: descarta tudo para não gravar extrato parcial.
        result.income.clear()
        result.errors[:] = [ParseError(0, INVALID_FILE)]
    return result


def _read_workbook(content: bytes, result: ParseResult) -> None:
    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        rows = scan_rows(workbook.worksheets[0])
        first = next(rows, ())
        reject_oversized(first)
        header = [normalize_label(str(cell or "")) for cell in first]
        missing = [label for label in COLUMNS.values() if normalize_label(label) not in header]
        if missing:
            result.errors.append(ParseError(1, f"Colunas da B3 ausentes: {', '.join(missing)}."))
            return
        index = {key: header.index(normalize_label(label)) for key, label in COLUMNS.items()}
        read = 0
        for line_number, row in enumerate(rows, start=2):
            reject_oversized(row)
            if not any(cell not in (None, "") for cell in row):
                continue
            if read >= MAX_ROWS:
                result.errors.append(
                    ParseError(
                        0, f"Arquivo com mais de {MAX_ROWS} linhas; o restante foi ignorado."
                    )
                )
                return
            read += 1
            try:
                event = _to_income(row, index)
            except (RowError, DomainError) as exc:
                result.errors.append(ParseError(line_number, str(exc)))
                continue
            if event is not None:
                result.income.append(event)
    finally:
        workbook.close()


def _income_kind(movement: str) -> IncomeKind | None:
    for prefix, kind in _INCOME_PREFIXES:
        if movement.startswith(prefix):
            return kind
    return None


def _to_income(row: Sequence[object], index: dict[str, int]) -> IncomeEvent | None:
    def cell(key: str) -> object:
        position = index[key]
        return row[position] if position < len(row) else None

    if normalize_label(str(cell("direction") or "")) != _CREDIT:
        return None
    kind = _income_kind(normalize_label(str(cell("movement") or "")))
    if kind is None:
        return None
    ticker = str(cell("product") or "").split(" - ", 1)[0].strip().upper()
    if not _B3_CODE.fullmatch(ticker):
        raise RowError("Provento sem código de negociação (renda fixa e Tesouro ainda não entram).")
    raw_value = cell("value")
    if raw_value is None or str(raw_value).strip() in _EMPTY:
        raise RowError("Provento sem valor creditado.")
    raw_quantity = cell("quantity")
    quantity = (
        None
        if raw_quantity is None or str(raw_quantity).strip() in _EMPTY
        else parse_decimal(raw_quantity, decimal_comma=True)
    )
    amount = parse_decimal(raw_value, decimal_comma=True)
    if amount != amount.quantize(_CENT):
        raise RowError("Valor creditado com mais de 2 casas decimais.")
    return IncomeEvent(
        pay_date=parse_date(cell("date")),
        ticker=ticker,
        kind=kind,
        amount=Money(amount, Currency.BRL),
        quantity=quantity,
    )
