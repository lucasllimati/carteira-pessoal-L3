"""Setor e segmento das empresas pelas rotas públicas do site da B3 (ADR 0012).

- Duas chamadas por empresa: `GetListedSupplementCompany` (a mesma dos proventos) dá o
  `codeCVM`; `GetDetail` com ele dá `industryClassification`, "Setor / Subsetor /
  Segmento". Se o complemento vier vazio (aconteceu em 17/12/2026), a busca
  `GetInitialCompanies` pelo código dá o `codeCVM` da linha com o mesmo código.
- Mesmas proteções de `b3_http` (sem cookies, prazo, tamanho, sem compressão). Sai só o
  código de 4 letras, no máximo `MAX_CODES` por busca. O `codeCVM` só com dígitos; o
  detalhe precisa ser da mesma empresa; as três partes passam pela limpeza do cadastro.
  Do mesmo detalhe saem o `cnpj` (só se passar nos dígitos verificadores) e o
  `companyName` (razão social, limpa), para a ficha do IRPF; estranho fica de fora.
  Qualquer coisa estranha põe o código em `failed`, sem lançar.
- Cache por código de um dia (o setor quase nunca muda); falha espera 10 minutos.
"""

import re
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace

import httpx

from carteira.adapters.market_data.b3_http import (
    TimedCache,
    download,
    encoded,
    load_json,
    no_cookie_client,
)
from carteira.domain.portfolio.cnpj import clean_cnpj
from carteira.domain.portfolio.profile import (
    MAX_LEGAL_NAME,
    MAX_SECTOR,
    Industry,
    IndustryFetch,
    InvalidProfileError,
    clean_label,
)

_SUPPLEMENT = "/listedCompaniesProxy/CompanyCall/GetListedSupplementCompany/"
_DETAIL = "/listedCompaniesProxy/CompanyCall/GetDetail/"
_SEARCH = "/listedCompaniesProxy/CompanyCall/GetInitialCompanies/"
_SEARCH_PAGE = 20
MAX_CODES = 100
MAX_PARALLEL = 4
TOTAL_DEADLINE_SECONDS = 45.0
CACHE_SECONDS = 86_400.0
FAILURE_SECONDS = 600.0
_CODE = re.compile(r"[A-Z][A-Z0-9]{3}")  # B3SA também é uma empresa
# A B3 troca vírgula por ponto ("Petróleo. Gás e Biocombustíveis"); abreviação curta fica.
_LOST_COMMA = re.compile(r"(?:(?<=\w{7})|\s+)\.\s+(?=\w)")
_CVM = re.compile(r"\d{1,10}")
_MAX_CNPJ_TEXT = 40


class B3ProfileProvider:
    def __init__(
        self, client: httpx.Client | None = None, *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._client = no_cookie_client(client)
        self._executor = ThreadPoolExecutor(max_workers=MAX_PARALLEL)
        self._clock = clock
        self._cache: TimedCache[str, Industry] = TimedCache(
            ok_seconds=CACHE_SECONDS, failed_seconds=FAILURE_SECONDS, clock=clock
        )

    def industries(self, companies: Iterable[str]) -> IndustryFetch:
        wanted = [code for code in sorted(set(companies)) if _CODE.fullmatch(code)]
        deadline = self._clock() + TOTAL_DEADLINE_SECONDS
        asked = wanted[:MAX_CODES]
        results = list(self._executor.map(lambda code: self._one(code, deadline), asked))
        found = {code: item for code, item in zip(asked, results, strict=True) if item}
        failed = [code for code, item in zip(asked, results, strict=True) if item is None]
        return IndustryFetch(found, sorted(failed + wanted[MAX_CODES:]))

    def _one(self, code: str, deadline: float) -> Industry | None:
        fresh, item = self._cache.get(code)
        if fresh:
            return item
        item = self._fetch(code, deadline)
        if item is None and self._clock() > deadline:
            return None  # prazo total estourado não é falha da B3: não guarda
        self._cache.put(code, item)
        return item

    def _fetch(self, code: str, deadline: float) -> Industry | None:
        cvm = self._cvm_code(code, deadline)
        if cvm is None:
            return None
        detail = self._json(_DETAIL + encoded({"codeCVM": cvm, "language": "pt-br"}), deadline)
        if not isinstance(detail, dict) or detail.get("issuingCompany") != code:
            return None
        industry = _industry(detail.get("industryClassification"))
        if industry is None:
            return None
        return replace(
            industry, cnpj=_cnpj(detail.get("cnpj")), company_name=_label(detail.get("companyName"))
        )

    def _cvm_code(self, code: str, deadline: float) -> str | None:
        supplement = self._json(
            _SUPPLEMENT + encoded({"issuingCompany": code, "language": "pt-br"}), deadline
        )
        cvm = supplement.get("codeCVM") if isinstance(supplement, dict) else None
        if isinstance(cvm, str) and _CVM.fullmatch(cvm):
            return cvm
        query = {"language": "pt-br", "pageNumber": 1, "pageSize": _SEARCH_PAGE, "company": code}
        found = self._json(_SEARCH + encoded(query), deadline)
        rows = found.get("results") if isinstance(found, dict) else None
        for row in rows if isinstance(rows, list) else []:
            if isinstance(row, dict) and row.get("issuingCompany") == code:
                cvm = row.get("codeCVM")
                return cvm if isinstance(cvm, str) and _CVM.fullmatch(cvm) else None
        return None

    def _json(self, path: str, deadline: float) -> object:
        body = download(self._client, path, deadline=deadline, clock=self._clock)
        if body is None:
            return None
        try:
            return load_json(body)
        except (ValueError, RecursionError):
            return None


def _cnpj(raw: object) -> str | None:
    """CNPJ do detalhe, só se for um CNPJ válido (qualquer outra coisa fica de fora)."""
    if not isinstance(raw, str) or len(raw) > _MAX_CNPJ_TEXT:
        return None
    try:
        return clean_cnpj(raw)
    except InvalidProfileError:
        return None


def _label(raw: object) -> str | None:
    if not isinstance(raw, str):
        return None
    try:
        return clean_label(raw, MAX_LEGAL_NAME)
    except InvalidProfileError:
        return None


def _industry(raw: object) -> Industry | None:
    if not isinstance(raw, str):
        return None
    parts = _LOST_COMMA.sub(", ", raw).split("/")
    if len(parts) != 3:  # noqa: PLR2004 - setor / subsetor / segmento
        return None
    try:
        sector, subsector, segment = (clean_label(part, MAX_SECTOR) for part in parts)
    except InvalidProfileError:
        return None
    if not (sector and subsector and segment):
        return None
    return Industry(sector, subsector, segment)
