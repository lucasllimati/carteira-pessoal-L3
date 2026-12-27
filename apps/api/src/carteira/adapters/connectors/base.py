"""Tipos e funções comuns aos leitores de arquivo (CSV, Excel)."""

import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal, InvalidOperation

from carteira.domain.brokers import broker_in_file, has_account_number, typed_broker
from carteira.domain.holdings import HoldingEntry
from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import CorporateEvent, Trade, TradeSide
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.issues import LoanExit
from carteira.domain.portfolio.rights import RightsMove

# Limites contra números absurdos (evitam overflow e valores sem sentido financeiro).
MAX_SIGNIFICANT_DIGITS = 20
MAX_ABS_EXPONENT = 15
MAX_NUMBER_CHARS = 48
_TICKER = re.compile(r"[A-Z0-9][A-Z0-9.\-]{0,11}")
INSTITUTION_COLUMN = "Instituição"  # opcional nos arquivos da B3
MAX_INSTITUTION = 80


@dataclass(frozen=True, slots=True)
class ParseError:
    """Problema numa linha do arquivo (linha 1 = cabeçalho; 0 = arquivo inteiro)."""

    line: int
    message: str


@dataclass(frozen=True, slots=True)
class FixedIncomeMovement:
    """Aporte ou resgate de renda fixa/Tesouro sem código de negociação (extrato B3).

    `product` (texto do Produto, espaços normalizados) identifica o investimento.
    """

    product: str
    asset_class: AssetClass
    entry: HoldingEntry


@dataclass(slots=True)
class ParseResult:
    trades: list[Trade] = field(default_factory=list)
    errors: list[ParseError] = field(default_factory=list)
    income: list[IncomeEvent] = field(default_factory=list)
    events: list[CorporateEvent] = field(default_factory=list)
    fixed_income: list[FixedIncomeMovement] = field(default_factory=list)
    # Direitos e recibos de subscrição (só o extrato de Movimentação; ADR 0030).
    rights: list[RightsMove] = field(default_factory=list)
    # Saídas sem preço (empréstimo) cuja volta não está neste arquivo: não são lançamentos.
    loans: list[LoanExit] = field(default_factory=list)
    # Linhas ignoradas de propósito, por tipo (rótulo como aparece no arquivo).
    skipped: dict[str, int] = field(default_factory=dict)
    # Linha do arquivo de cada negociação/evento (quando o leitor informa), para
    # explicar recusas na importação.
    trade_lines: list[int] = field(default_factory=list)
    event_lines: list[int] = field(default_factory=list)

    def clear(self) -> None:
        """Descarta o que foi lido (falha no meio da leitura do arquivo)."""
        for items in (self.trades, self.income, self.events, self.fixed_income, self.rights):
            items.clear()
        self.loans.clear()
        self.skipped.clear()
        self.trade_lines.clear()
        self.event_lines.clear()


class RowError(ValueError):
    """Valor inválido numa célula; a mensagem vai ao usuário (pt-BR, sem dados)."""


def read_broker(raw: object, *, typed: bool = False) -> str | None:
    """A corretora da linha, com o nome curto se for conhecida (`typed`: a pessoa escreveu a
    planilha; só troca o nome exato). Só informa: com cara de número de conta, fica de fora
    em vez de recusar a linha."""
    whole = clean_cell_text(raw)
    text = whole[:MAX_INSTITUTION].strip()
    if not text or has_account_number(whole):
        return None
    return typed_broker(text) if typed else broker_in_file(text)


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
        value = Decimal(raw)
    elif isinstance(raw, float):
        value = Decimal(repr(raw))  # menor representação decimal do float (10.53 → 10.53)
    else:
        value = _decimal_from_text(raw, decimal_comma=decimal_comma)
    # Células numéricas também passam pelos limites (1E999 vira infinito no float).
    if not value.is_finite():
        raise RowError("Número inválido.")
    if (
        len(value.as_tuple().digits) > MAX_SIGNIFICANT_DIGITS
        or abs(value.adjusted()) > MAX_ABS_EXPONENT
    ):
        raise RowError("Número fora do intervalo aceito.")
    return value


def _decimal_from_text(raw: object, *, decimal_comma: bool) -> Decimal:
    if len(str(raw)) > MAX_NUMBER_CHARS:  # antes de qualquer trabalho proporcional ao tamanho
        raise RowError("Número fora do intervalo aceito.")
    text = str(raw).replace("R$", "").replace("US$", "").replace("\xa0", "").replace(" ", "")
    if decimal_comma:
        text = _from_comma(text)
    try:
        return Decimal(text)
    except InvalidOperation:
        raise RowError("Número inválido.") from None


_THOUSANDS = re.compile(r"[+-]?[1-9]\d{0,2}(?:\.\d{3})+")


def _from_comma(text: str) -> str:
    """Número brasileiro para o `Decimal`. O ponto só é milhar em grupos de três ("1.234,56",
    "1.500"); sozinho em outro lugar ("10.53", "0.500") é a casa decimal, como na tela. Tirar todo
    ponto lia "10.53" como 1053, cem vezes maior e sem aviso."""
    whole, comma, fraction = text.partition(",")
    if "." not in whole:
        return f"{whole}.{fraction}" if comma else whole
    if _THOUSANDS.fullmatch(whole):
        whole = whole.replace(".", "")
        return f"{whole}.{fraction}" if comma else whole
    if comma or whole.count(".") > 1:
        raise RowError("Número inválido.")
    return whole


def clean_cell_text(raw: object) -> str:
    """Texto de célula comparável e seguro de exibir: NFKC, sem caracteres de controle
    ou invisíveis (categoria Unicode C, como U+200B e U+202E) e espaços normalizados."""
    text = unicodedata.normalize("NFKC", str(raw or ""))
    text = "".join(char for char in text if not unicodedata.category(char).startswith("C"))
    return " ".join(text.split())


def parse_ticker(raw: object) -> str:
    """Código de negociação: 1 a 12 caracteres, letras, números, ponto ou hífen."""
    ticker = str(raw or "").strip().upper()
    if not _TICKER.fullmatch(ticker):
        raise RowError("Ticker inválido (use só letras, números, ponto ou hífen).")
    return ticker
