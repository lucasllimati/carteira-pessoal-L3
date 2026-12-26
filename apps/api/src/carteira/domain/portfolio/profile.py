"""Cadastro do ativo para a distribuição da carteira (plano 2026-11-28-asset-distribution).

- **Região:** nacional ou internacional. Automática pela moeda (dólar é internacional)
  e pela classe (BDR, stock, ETF do exterior e REIT expõem a pessoa a outro mercado
  mesmo negociados aqui); a pessoa pode trocar (ETF em reais de índice estrangeiro).
- **Setor (ramo), segmento e gestora:** texto livre da pessoa ou sugerido pela B3,
  limpo aqui: aparado, espaços repetidos viram um, sem caracteres de controle nem de
  formatação invisível, com tamanho máximo. Vazio vale "não informado".
"""

import re
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from carteira.domain.errors import DomainError
from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import AssetClass

MAX_SECTOR = 60
MAX_SEGMENT = 60
MAX_CATEGORY = 40  # nome livre da pessoa, sem efeito em imposto nem em metas
MAX_MANAGER = 80
MAX_ADMINISTRATOR = 80
MAX_LEGAL_NAME = 120  # razão social da empresa ou do fundo (ficha do IRPF)
_SPACES = re.compile(r"\s+")
# Controle, formatação invisível, surrogate solto (o JSON aceita "\ud800" e o banco não),
# uso privado e não atribuído.
_REFUSED = frozenset({"Cc", "Cf", "Cs", "Co", "Cn"})
_FOREIGN = frozenset(
    {AssetClass.BDRS, AssetClass.STOCKS, AssetClass.ETFS_EXTERIOR, AssetClass.REITS}
)


class Region(StrEnum):
    NACIONAL = "nacional"
    INTERNACIONAL = "internacional"


class InvalidProfileError(DomainError):
    """Texto do cadastro fora do formato (controle, invisível ou longo demais)."""


def default_region(asset_class: AssetClass, currency: Currency) -> Region:
    if currency is not Currency.BRL or asset_class in _FOREIGN:
        return Region.INTERNACIONAL
    return Region.NACIONAL


def clean_label(raw: str | None, limit: int) -> str | None:
    """Texto limpo do cadastro; `None` quando vazio."""
    if raw is None:
        return None
    if any(unicodedata.category(char) in _REFUSED for char in raw):
        msg = "Use só letras, números e pontuação comum."
        raise InvalidProfileError(msg)
    text = _SPACES.sub(" ", raw).strip()
    if not text:
        return None
    if len(text) > limit:
        msg = f"Use no máximo {limit} caracteres."
        raise InvalidProfileError(msg)
    return text


@dataclass(frozen=True, slots=True)
class Industry:
    """Classificação setorial da B3: setor (o "ramo"), subsetor e segmento."""

    sector: str
    subsector: str
    segment: str
    # Ficha do IRPF (só a B3 dá): CNPJ conferido e razão social limpa, ou nada.
    cnpj: str | None = None
    company_name: str | None = None


@dataclass(frozen=True, slots=True)
class IndustryFetch:
    found: dict[str, Industry] = field(default_factory=dict)  # código pedido → setor
    failed: list[str] = field(default_factory=list)


class IndustryProvider(Protocol):
    def industries(self, companies: Iterable[str]) -> IndustryFetch: ...


class CompanyProvider(Protocol):
    """Setor e segmento pelo código de negociação (BDRs, stocks, REITs e ações)."""

    def companies(self, tickers: Mapping[str, Currency]) -> IndustryFetch: ...


@dataclass(frozen=True, slots=True)
class FundInfo:
    """Gestora e administrador de um fundo, pelo cadastro oficial da CVM."""

    manager: str | None
    administrator: str | None
    cnpj: str | None = None  # ficha do IRPF
    name: str | None = None  # razão social (denominação na CVM)


@dataclass(frozen=True, slots=True)
class FundFetch:
    found: dict[str, FundInfo] = field(default_factory=dict)  # código de 4 letras → fundo
    failed: list[str] = field(default_factory=list)


class FundRegistryProvider(Protocol):
    def funds(self, codes: Iterable[str]) -> FundFetch: ...
