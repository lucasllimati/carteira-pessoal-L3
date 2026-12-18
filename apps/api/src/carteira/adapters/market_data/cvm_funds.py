"""Gestora e administrador dos fundos da B3 pelos dados abertos da CVM (ADR 0012).

- Fonte oficial e aberta (dados.cvm.gov.br), não é raspagem: dois arquivos públicos
  baixados **inteiros**, então nada da carteira sai do computador (nem os códigos).
  - `FII/DOC/INF_MENSAL/DADOS/inf_mensal_fii_<ano>.zip` → `inf_mensal_fii_geral_<ano>.csv`:
    ISIN da cota → CNPJ do fundo (o informe mais recente de cada ISIN). Sem o arquivo do
    ano (janeiro), usa o do ano anterior. ETFs e Fiagros não estão nele: o CNPJ deles vem
    da lista fixa `known_assets.FUND_CNPJS`.
  - `FI/CAD/DADOS/registro_fundo_classe.zip` → `registro_fundo.csv`: CNPJ → gestor,
    administrador e denominação social (o registro "Em Funcionamento Normal" vence os
    outros). O CNPJ e a denominação vão para a ficha do IRPF.
- O segmento da CVM é autodeclarado e não bate com o mercado (Logística em fundo de
  papel); por isso só gestora e administrador saem daqui. Setor e segmento vêm da lista
  fixa ou da pessoa.
- Proteções: host fixo, User-Agent genérico, sem cookies, proxy nem redirecionamento;
  ZIP até 40 MB com prazo total de 120 s (não só por operação); cada CSV lido em
  streaming até 60 MB descomprimidos com teto na leitura (contra ZIP-bomba), só o membro
  esperado; nomes limpos pelo domínio antes e depois das iniciais maiúsculas (até 80).
- Índice guardado por um dia; falha espera uma hora e nunca apaga um índice bom. Uma
  atualização por vez e sem fila: quem chega durante o download recebe o índice anterior
  (ou "falhou"), então uma CVM lenta não segura a trava da B3 de outras pessoas.
"""

import csv
import io
import logging
import re
import threading
import time
import zipfile
from collections.abc import Callable, Iterable, Iterator
from datetime import UTC, datetime
from typing import IO

import httpx

from carteira.adapters.market_data.b3_http import HEADERS, no_cookie_client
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

logger = logging.getLogger(__name__)

BASE_URL = "https://dados.cvm.gov.br/dados"
MAX_ZIP_BYTES = 40_000_000
MAX_CSV_BYTES = 60_000_000
DOWNLOAD_TIMEOUT_SECONDS = 60.0
TOTAL_DEADLINE_SECONDS = 120.0
INDEX_SECONDS = 86_400.0
FAILURE_SECONDS = 3_600.0
_CODE = re.compile(r"[A-Z0-9]{4}")
_FII_ISIN = re.compile(r"BR([A-Z]{4})CTF[A-Z0-9]{2}[0-9]")
# Pontuação fora; letras ficam (CNPJ alfanumérico, IN RFB 2.229/2024).
_NOT_CNPJ = re.compile(r"[^0-9A-Z]")
_UPPER_WORDS = frozenset(
    {
        "XP",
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


class _CvmError(ValueError):
    """Arquivo da CVM ausente ou fora do formato: todos os códigos falham."""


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
        self._lock = threading.Lock()
        self._index: dict[str, FundInfo] = {}
        self._stored_at = 0.0
        self._failed_at = 0.0

    def funds(self, codes: Iterable[str]) -> FundFetch:
        wanted = sorted({code for code in codes if _CODE.fullmatch(code)})
        index = self._current_index()
        found = {code: index[code] for code in wanted if code in index}
        return FundFetch(found, [code for code in wanted if code not in found])

    def _fresh(self) -> bool:
        now = self._clock()
        if self._index and now - self._stored_at < INDEX_SECONDS:
            return True
        return bool(self._failed_at) and now - self._failed_at < FAILURE_SECONDS

    def _current_index(self) -> dict[str, FundInfo]:
        """O índice código → fundo, baixado no máximo uma vez por dia."""
        if self._fresh():
            return self._index
        if not self._lock.acquire(blocking=False):
            return self._index  # outra busca está baixando: serve o anterior, sem fila
        try:
            if self._fresh():
                return self._index
            try:
                built = self._build()
            except Exception as exc:
                logger.warning("cvm funds index failed: %s", type(exc).__name__)
                self._failed_at = self._clock()
                return self._index  # falha não apaga o índice bom
            if built:
                self._index, self._stored_at, self._failed_at = built, self._clock(), 0.0
            else:
                self._failed_at = self._clock()
            return self._index
        finally:
            self._lock.release()

    def _build(self) -> dict[str, FundInfo]:
        deadline = self._clock() + TOTAL_DEADLINE_SECONDS
        cnpj_by_code = {**FUND_CNPJS, **self._codes(deadline)}
        wanted = set(cnpj_by_code.values())
        people: dict[str, tuple[bool, FundInfo]] = {}
        rows = self._rows("FI/CAD/DADOS/registro_fundo_classe.zip", "registro_fundo.csv", deadline)
        for row in rows:
            cnpj = _NOT_CNPJ.sub("", (row.get("CNPJ_Fundo") or "").upper())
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

    def _codes(self, deadline: float) -> dict[str, str]:
        """Código de 4 letras do FII → CNPJ, pelo ISIN do informe mensal mais recente."""
        for year in (self._year(), self._year() - 1):
            path = f"FII/DOC/INF_MENSAL/DADOS/inf_mensal_fii_{year}.zip"
            latest: dict[str, tuple[str, str]] = {}
            try:
                for row in self._rows(path, f"inf_mensal_fii_geral_{year}.csv", deadline):
                    found = _FII_ISIN.fullmatch(row.get("Codigo_ISIN") or "")
                    if not found:
                        continue
                    day = row.get("Data_Referencia") or ""
                    code = found.group(1)
                    if code not in latest or day >= latest[code][0]:
                        cnpj = _NOT_CNPJ.sub("", (row.get("CNPJ_Fundo_Classe") or "").upper())
                        latest[code] = (day, cnpj)
            except _CvmError:
                continue
            if latest:
                return {code: cnpj for code, (_, cnpj) in latest.items() if cnpj}
        raise _CvmError("informe mensal")

    def _rows(self, path: str, member: str, deadline: float) -> Iterator[dict[str, str]]:
        """Linhas do CSV dentro do ZIP, em streaming (sem guardar o arquivo inteiro)."""
        with zipfile.ZipFile(io.BytesIO(self._download(path, deadline))) as archive:
            try:
                info = archive.getinfo(member)
            except KeyError:
                raise _CvmError("membro") from None
            if info.file_size > MAX_CSV_BYTES:
                raise _CvmError("tamanho")
            with archive.open(info) as raw:
                text = io.TextIOWrapper(
                    io.BufferedReader(_Limited(raw, MAX_CSV_BYTES)),
                    encoding="latin-1",
                    newline="",
                )
                yield from csv.DictReader(text, delimiter=";")

    def _download(self, path: str, deadline: float) -> bytes:
        remaining = deadline - self._clock()
        if remaining <= 0:
            raise _CvmError("prazo")
        timeout = httpx.Timeout(min(DOWNLOAD_TIMEOUT_SECONDS, remaining), pool=2.0)
        url = f"{BASE_URL}/{path}"
        body = bytearray()
        headers = {"User-Agent": HEADERS["User-Agent"]}
        with self._client.stream("GET", url, headers=headers, timeout=timeout) as response:
            if response.status_code != httpx.codes.OK:
                raise _CvmError("http")
            declared = response.headers.get("content-length", "")
            if declared.isdigit() and int(declared) > MAX_ZIP_BYTES:
                raise _CvmError("tamanho")
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > MAX_ZIP_BYTES:
                    raise _CvmError("tamanho")
                if self._clock() > deadline:
                    raise _CvmError("prazo")
        return bytes(body)


class _Limited(io.RawIOBase):
    """Leitura descomprimida com teto (o tamanho declarado no ZIP pode mentir)."""

    def __init__(self, inner: IO[bytes], limit: int) -> None:
        self._inner = inner
        self._left = limit

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: bytearray | memoryview) -> int:  # type: ignore[override]
        if self._left <= 0:
            raise _CvmError("tamanho")
        data = self._inner.read(min(len(buffer), self._left))
        self._left -= len(data)
        buffer[: len(data)] = data
        return len(data)
