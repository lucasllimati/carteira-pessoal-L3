"""Tipos e funções comuns aos leitores de arquivo (CSV, Excel)."""

import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from carteira.domain.ledger import Trade, TradeSide


@dataclass(frozen=True, slots=True)
class ParseError:
    """Problema numa linha do arquivo (linha 1 = cabeçalho; 0 = arquivo inteiro)."""

    line: int
    message: str


@dataclass(slots=True)
class ParseResult:
    trades: list[Trade] = field(default_factory=list)
    errors: list[ParseError] = field(default_factory=list)


class RowError(ValueError):
    """Valor inválido numa célula; a mensagem vai ao usuário (pt-BR, sem dados)."""


def normalize_label(text: str) -> str:
    """Rótulo comparável: minúsculo, sem acentos e sem espaços nas pontas."""
    decomposed = unicodedata.normalize("NFKD", text.strip().lower())
    return "".join(char for char in decomposed if not unicodedata.combining(char))


def parse_side(raw: object) -> TradeSide:
    value = normalize_label(str(raw))
    if value in {"compra", "c", "buy"}:
        return TradeSide.BUY
    if value in {"venda", "v", "sell"}:
        return TradeSide.SELL
    raise RowError("Operação deve ser compra ou venda.")


def parse_date(raw: object) -> date:
    if isinstance(raw, datetime):
        return raw.date()
    if isinstance(raw, date):
        return raw
    text = str(raw).strip()
    for pattern in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, pattern).date()  # noqa: DTZ007 - só a data
        except ValueError:
            continue
    raise RowError("Data inválida (use DD/MM/AAAA ou AAAA-MM-DD).")


def parse_decimal(raw: object, *, decimal_comma: bool) -> Decimal:
    """Número em texto ou célula; aceita "R$", milhar e vírgula decimal brasileira."""
    if isinstance(raw, bool):
        raise RowError("Número inválido.")
    if isinstance(raw, int):
        return Decimal(raw)
    if isinstance(raw, float):
        return Decimal(repr(raw))  # menor representação decimal do float (10.53 → 10.53)
    text = str(raw).replace("R$", "").replace("US$", "").replace("\xa0", "").replace(" ", "")
    if decimal_comma:
        text = text.replace(".", "").replace(",", ".")
    try:
        value = Decimal(text)
    except InvalidOperation:
        raise RowError("Número inválido.") from None
    if not value.is_finite():
        raise RowError("Número inválido.")
    return value
