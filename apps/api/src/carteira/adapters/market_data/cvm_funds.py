"""Gestora e administrador dos fundos da B3 pelos dados abertos da CVM (ADR 0012).

- Fonte oficial e aberta (dados.cvm.gov.br), não é raspagem: dois arquivos públicos
  baixados **inteiros**, então nada da carteira sai do computador (nem os códigos).
  - `FII/DOC/INF_MENSAL/DADOS/inf_mensal_fii_<ano>.zip` → `inf_mensal_fii_geral_<ano>.csv`:
    ISIN da cota → CNPJ do fundo (o informe mais recente de cada ISIN). Sem o arquivo do
    ano (janeiro), usa o do ano anterior. ETFs, Fiagros e FI-Infra não estão nele: o CNPJ vem
    da lista fixa `known_assets.FUND_CNPJS`.
  - `FI/CAD/DADOS/registro_fundo_classe.zip` → `registro_fundo.csv`: CNPJ → gestor,
    administrador e denominação social (o registro "Em Funcionamento Normal" vence os
    outros). O CNPJ e a denominação vão para a ficha do IRPF.
- O segmento da CVM é autodeclarado e não bate com o mercado (Logística em fundo de
  papel); por isso só gestora e administrador saem daqui. Setor e segmento vêm da lista
  fixa ou da pessoa.
- Download, proteções, escolha do CNPJ e índice de um dia: `cvm_files.py`.
"""

import re
import time
from collections.abc import Callable, Iterable
from datetime import UTC, datetime

import httpx

from carteira.adapters.market_data.b3_http import no_cookie_client
from carteira.adapters.market_data.cvm_files import CvmError, CvmFiles, DailyIndex, cnpj_of
from carteira.domain.portfolio.cnpj import clean_cnpj
from carteira.domain.portfolio.known_assets import FUND_CNPJS
from carteira.domain.portfolio.profile import (
    MAX_ADMINISTRATOR,
    MAX_LEGAL_NAME,
    MAX_MANAGER,
    FundFetch,
    FundInfo,
    InvalidProfileError,
    clean_label,
)

_CODE = re.compile(r"[A-Z0-9]{4}")
_UPPER_WORDS = frozenset(
    {
        "XP",
        "AF",
        "RB",
        "RBR",
        "SPX",
        "TG",
        "TRX",
        "VBI",
        "BTG",
        "BNP",
        "BB",
        "QR",
        "QI",
        "DTVM",
        "CCTVM",
        "S.A.",
        "S.A",
        "S/A",
        "SA",
        "HSI",
        "BRL",
        "S3",
        "II",
        "III",
    }
)
_LOWER_WORDS = frozenset({"de", "da", "do", "das", "dos", "e"})


def pretty_name(raw: str) -> str:
    """ "PATRIA INVESTIMENTOS LTDA" → "Patria Investimentos Ltda" (siglas mantidas)."""
    words = []
    for index, word in enumerate(raw.split()):
        if word.upper() in _UPPER_WORDS:
            words.append(word.upper())
        elif index > 0 and word.lower() in _LOWER_WORDS:
            words.append(word.lower())
        else:
            words.append(word[:1].upper() + word[1:].lower())
    return " ".join(words)


def _name(raw: str, limit: int) -> str | None:
    """Nome limpo, com iniciais maiúsculas e conferido de novo (maiúsculas podem crescer
    o texto: "ß" vira "SS"); fora do formato, descartado."""
    try:
        cleaned = clean_label(raw, limit)
        return clean_label(pretty_name(cleaned), limit) if cleaned else None
    except InvalidProfileError:
        return None


def _valid_cnpj(digits: str) -> str | None:
    try:
        return clean_cnpj(digits)
    except InvalidProfileError:
        return None


class CvmFundProvider:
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
        self._index = DailyIndex("funds", self._build, clock)

    def funds(self, codes: Iterable[str]) -> FundFetch:
        wanted = sorted({code for code in codes if _CODE.fullmatch(code)})
        index = self._index.current()
        found = {code: index[code] for code in wanted if code in index}
        return FundFetch(found, [code for code in wanted if code not in found])

    def _build(self) -> dict[str, FundInfo]:
        files = CvmFiles(self._client, self._clock)
        year = self._year()
        codes = files.fii_codes(year) or files.fii_codes(year - 1)
        if not codes:
            raise CvmError("informe mensal")
        cnpj_by_code = {**FUND_CNPJS, **codes}
        wanted = set(cnpj_by_code.values())
        people: dict[str, tuple[bool, FundInfo]] = {}
        rows = files.rows("FI/CAD/DADOS/registro_fundo_classe.zip", "registro_fundo.csv")
        for row in rows:
            cnpj = cnpj_of(row.get("CNPJ_Fundo"))
            if cnpj not in wanted:
                continue
            active = row.get("Situacao") == "Em Funcionamento Normal"
            if cnpj in people and people[cnpj][0] and not active:
                continue
            info = FundInfo(
                manager=_name(row.get("Gestor") or "", MAX_MANAGER),
                administrator=_name(row.get("Administrador") or "", MAX_ADMINISTRATOR),
                cnpj=_valid_cnpj(cnpj),
                name=_name(row.get("Denominacao_Social") or "", MAX_LEGAL_NAME),
            )
            people[cnpj] = (active, info)
        return {code: people[cnpj][1] for code, cnpj in cnpj_by_code.items() if cnpj in people}
