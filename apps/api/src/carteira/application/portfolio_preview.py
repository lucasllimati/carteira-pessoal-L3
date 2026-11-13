"""Caso de uso: calcular a carteira a partir de um arquivo enviado, sem gravar nada."""

from dataclasses import dataclass

from carteira.adapters.connectors.b3_negociacao.parser import parse_b3_negociacao
from carteira.adapters.connectors.base import ParseError
from carteira.adapters.connectors.template_csv.parser import parse_template_csv
from carteira.domain.errors import DomainError
from carteira.domain.portfolio.position import PortfolioState, build_portfolio

_ZIP_MAGIC = b"PK\x03\x04"  # .xlsx é um zip
_TEXT_SUFFIXES = (".csv", ".txt")


class UnsupportedFileTypeError(DomainError):
    """Formato de arquivo que nenhum leitor reconhece."""


@dataclass(frozen=True, slots=True)
class PortfolioPreview:
    source: str
    trades_read: int
    errors: tuple[ParseError, ...]
    state: PortfolioState


def preview_portfolio(filename: str, content: bytes) -> PortfolioPreview:
    """Detecta o formato pelo conteúdo (magic bytes) e extensão e calcula a carteira.

    Erros de linha não impedem o cálculo; erros de domínio (venda maior que a posição,
    day trade, moedas misturadas) propagam como `DomainError`.
    """
    if content.startswith(_ZIP_MAGIC):
        source, parsed = "b3_negociacao", parse_b3_negociacao(content)
    elif filename.lower().endswith(_TEXT_SUFFIXES):
        source, parsed = "template_csv", parse_template_csv(content)
    else:
        raise UnsupportedFileTypeError(
            "Formato não suportado. Envie o modelo CSV ou o Excel de Negociação da B3 (.xlsx)."
        )
    return PortfolioPreview(
        source=source,
        trades_read=len(parsed.trades),
        errors=tuple(parsed.errors),
        state=build_portfolio(parsed.trades),
    )
