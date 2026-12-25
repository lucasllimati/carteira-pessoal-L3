"""Caso de uso: calcular a carteira a partir de um arquivo enviado, sem gravar nada."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal

from carteira.adapters.connectors.b3_movimentacao.parser import parse_b3_movimentacao
from carteira.adapters.connectors.b3_negociacao.parser import parse_b3_negociacao
from carteira.adapters.connectors.base import ParseError, ParseResult, normalize_label
from carteira.adapters.connectors.portfolio_sheet.parser import is_portfolio_sheet
from carteira.adapters.connectors.template_csv.parser import parse_template_csv
from carteira.adapters.connectors.xlsx import first_row_labels
from carteira.domain.errors import DomainError
from carteira.domain.ledger import LedgerEntry
from carteira.domain.portfolio.position import (
    PortfolioState,
    apply_candidates,
    build_portfolio,
)
from carteira.domain.portfolio.trading_costs import YearCosts

_ZIP_MAGIC = b"PK\x03\x04"  # .xlsx é um zip
_TEXT_SUFFIXES = (".csv", ".txt")
# Colunas que só o Excel de Movimentação da B3 tem (o de Negociação não).
_MOVIMENTACAO_LABELS = {normalize_label("Entrada/Saída"), normalize_label("Movimentação")}


class UnsupportedFileTypeError(DomainError):
    """Formato de arquivo que nenhum leitor reconhece."""


class PortfolioSheetFileError(Exception):
    """É a planilha que o app gerou (`portfolio_sheet`): mostra o antes e depois, não importa.

    Não é `DomainError`: a API responde com um `code` e a tela abre a conferência.
    """

    code = "portfolio_sheet"

    def __init__(self) -> None:
        super().__init__("Esta é a planilha da carteira: confira as mudanças antes de gravar.")


@dataclass(frozen=True, slots=True)
class PortfolioPreview:
    source: str
    trades_read: int
    errors: tuple[ParseError, ...]
    state: PortfolioState
    # Só na carteira salva; a prévia de um arquivo não mostra custos por ano.
    costs: tuple[YearCosts, ...] = ()
    # Código → corretoras em que ainda há saldo (só na carteira salva).
    brokers: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    # Código → (corretora ou `None`, %), idem.
    broker_split: Mapping[str, tuple[tuple[str | None, Decimal], ...]] = field(default_factory=dict)
    # Os lançamentos lidos (só na carteira salva), para não buscar duas vezes.
    entries: Sequence[LedgerEntry] = ()


def parse_file(filename: str, content: bytes) -> tuple[str, ParseResult]:
    """Escolhe o leitor pelo conteúdo (magic bytes do .xlsx e cabeçalho) e pela extensão."""
    if is_portfolio_sheet(filename, content):
        raise PortfolioSheetFileError
    if content.startswith(_ZIP_MAGIC):
        labels = set(first_row_labels(content) or [])
        if _MOVIMENTACAO_LABELS.issubset(labels):
            return "b3_movimentacao", parse_b3_movimentacao(content)
        return "b3_negociacao", parse_b3_negociacao(content)
    if filename.lower().endswith(_TEXT_SUFFIXES):
        return "template_csv", parse_template_csv(content)
    raise UnsupportedFileTypeError(
        "Formato não suportado. Envie o modelo CSV ou o Excel de Negociação ou de "
        "Movimentação da B3 (.xlsx)."
    )


def preview_portfolio(filename: str, content: bytes) -> PortfolioPreview:
    """Calcula a carteira do arquivo. Erros de linha não impedem o cálculo; erros de
    domínio (venda maior que a posição, moedas misturadas) propagam."""
    source, parsed = parse_file(filename, content)
    if source != "b3_movimentacao":
        return PortfolioPreview(
            source=source,
            trades_read=len(parsed.trades),
            errors=tuple(parsed.errors),
            state=build_portfolio(parsed.trades),
        )
    # Extrato de Movimentação: costuma começar no meio do histórico, então o que não
    # fecha é listado como erro de linha e o resto entra (como na importação).
    entries: list[LedgerEntry] = [*parsed.trades, *parsed.events]
    lines = [*parsed.trade_lines, *parsed.event_lines]
    outcome = apply_candidates([], entries)
    rejected = [
        ParseError(lines[i] if i < len(lines) else 0, f"Não entrou ({entries[i].ticker}): {why}")
        for i, why in outcome.rejected
    ]
    return PortfolioPreview(
        source=source,
        trades_read=len(entries),
        errors=(*parsed.errors, *rejected),
        state=build_portfolio([entries[i] for i in outcome.accepted]),
    )
