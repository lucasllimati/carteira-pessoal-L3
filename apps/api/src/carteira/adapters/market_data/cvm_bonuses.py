"""Bonificações pelos arquivos públicos da CVM (ADR 0048): valor por ação e comunicados.

- `fre_cia_aberta_<ano>.zip` (formulário de referência), `capital_social_aumento`: o preço de
  emissão de cada bonificação. Cada arquivo cobre cerca de três anos, e a CVM parou de publicar
  essa tabela em 2023: bastam os de 2020 e 2022, que vão de 2017 a 2022.
- `ipe_cia_aberta_<ano>.zip`, de 2023 em diante: título e link dos fatos relevantes e avisos aos
  acionistas que falam em bonificação, menos os do leilão de frações. O valor está no
  texto do PDF, que o app não lê.
- Só links do site da CVM (`rad.cvm.gov.br`); outro endereço é descartado.
- Arquivos inteiros, baixados só quando falta o valor de alguma bonificação: nada da carteira
  sai. Um arquivo que não existe é pulado; outra falha mantém o índice de ontem.
"""

import time
from collections.abc import Callable, Mapping
from datetime import UTC, date, datetime
from decimal import Decimal, InvalidOperation

import httpx

from carteira.adapters.market_data.b3_http import no_cookie_client
from carteira.adapters.market_data.cvm_balances import company_codes
from carteira.adapters.market_data.cvm_files import (
    CvmError,
    CvmFiles,
    CvmMissingError,
    DailyIndex,
    cnpj_of,
    whole_number,
)
from carteira.domain.portfolio.event_prices import BonusPrice, CompanyBonuses, Filing

PRICE_YEARS = (2020, 2022)
FIRST_FILINGS = 2023
_LINK = "https://www.rad.cvm.gov.br/"
_MAX_LINK, _MAX_TITLE, _MAX_DIGITS = 400, 160, 40
_PRICE_LIMIT, _PERCENTAGE_LIMIT = Decimal(10) ** 6, Decimal(10) ** 4
_PLACES = Decimal("1e-8")
_PER_SHARE = "R$ por Unidade"
_CATEGORIES = frozenset({"Fato Relevante", "Aviso aos Acionistas"})
_WORD = "bonifica"
_LEFTOVERS = ("fraç", "leil")  # o leilão das sobras vem meses depois e não traz o valor


def _day(raw: str | None) -> date | None:
    try:
        return date.fromisoformat(raw or "")
    except ValueError:
        return None


def _positive(raw: str | None, limit: Decimal) -> Decimal | None:
    text = (raw or "").strip()
    if not text or len(text) > _MAX_DIGITS:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    return value if value.is_finite() and 0 < value < limit else None


class CvmBonusProvider:
    def __init__(
        self,
        client: httpx.Client | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
        year: Callable[[], int] = lambda: datetime.now(UTC).year,
    ) -> None:
        self._client = no_cookie_client(client)
        self._clock = clock
        self._year = year
        self._index = DailyIndex("bonuses", self._build, clock)

    def bonuses(self) -> Mapping[str, CompanyBonuses]:
        return self._index.current()

    def _build(self) -> dict[str, CompanyBonuses]:
        files = CvmFiles(self._client, self._clock)
        this_year = self._year()
        codes = company_codes(files, this_year) or company_codes(files, this_year - 1)
        if not codes:
            raise CvmError("formulário cadastral")
        prices: dict[str, set[BonusPrice]] = {}
        for year in PRICE_YEARS:
            for cnpj, found in _prices(files, year).items():
                prices.setdefault(cnpj, set()).update(found)
        filings: dict[str, list[Filing]] = {}
        for year in range(FIRST_FILINGS, this_year + 1):
            _read_filings(files, year, filings)
        return {
            code: CompanyBonuses(
                tuple(sorted(prices.get(cnpj, ()), key=lambda item: (item.day, item.price))),
                tuple(sorted(filings.get(cnpj, ()), key=lambda item: item.day)),
            )
            for code, cnpj in codes.items()
            if cnpj in prices or cnpj in filings
        }


def _prices(files: CvmFiles, year: int) -> dict[str, set[BonusPrice]]:
    """Da maior `Versao` do formulário de cada empresa."""
    best: dict[str, tuple[int, set[BonusPrice]]] = {}
    path = f"CIA_ABERTA/DOC/FRE/DADOS/fre_cia_aberta_{year}.zip"
    try:
        for row in files.rows(path, f"fre_cia_aberta_capital_social_aumento_{year}.csv"):
            text = (
                f"{row.get('Criterio_Determinacao_Preco_Emissao')} "
                f"{row.get('Forma_Integralizacao')}"
            )
            day = _day(row.get("Data_Emissao")) or _day(row.get("Data_Deliberacao"))
            price = _positive(row.get("Preco_Emissao"), _PRICE_LIMIT)
            percentage = _positive(row.get("Subscricao_Capital_Anterior"), _PERCENTAGE_LIMIT)
            cnpj = cnpj_of(row.get("CNPJ_Companhia"))
            if (
                _WORD not in text.lower()
                or row.get("Fator_Cotacao") != _PER_SHARE
                or not cnpj
                or day is None
                or price is None
                or percentage is None
            ):
                continue
            version = whole_number(row.get("Versao")) or 0
            if cnpj not in best or version > best[cnpj][0]:
                best[cnpj] = (version, set())
            if version == best[cnpj][0]:
                best[cnpj][1].add(BonusPrice(day, percentage, price.quantize(_PLACES)))
    except CvmMissingError:
        return {}
    return {cnpj: found for cnpj, (_, found) in best.items()}


def _read_filings(files: CvmFiles, year: int, filings: dict[str, list[Filing]]) -> None:
    path = f"CIA_ABERTA/DOC/IPE/DADOS/ipe_cia_aberta_{year}.zip"
    try:
        for row in files.rows(
            path, f"ipe_cia_aberta_{year}.csv", keep=lambda line: _WORD in line.lower()
        ):
            title = " ".join((row.get("Assunto") or "").split())
            url = row.get("Link_Download") or ""
            day, cnpj = _day(row.get("Data_Entrega")), cnpj_of(row.get("CNPJ_Companhia"))
            if (
                row.get("Categoria") in _CATEGORIES
                and _WORD in title.lower()
                and not any(word in title.lower() for word in _LEFTOVERS)
                and url.startswith(_LINK)
                and len(url) <= _MAX_LINK
                and day is not None
                and cnpj
            ):
                filings.setdefault(cnpj, []).append(Filing(day, title[:_MAX_TITLE], url))
    except CvmMissingError:
        return
