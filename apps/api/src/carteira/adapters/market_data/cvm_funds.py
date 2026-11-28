"""Gestora e administrador dos FIIs pelos dados abertos da CVM (ADR 0012).

- Fonte oficial e aberta (dados.cvm.gov.br), não é raspagem: dois arquivos públicos
  baixados **inteiros**, então nada da carteira sai do computador (nem os códigos).
  - `FII/DOC/INF_MENSAL/DADOS/inf_mensal_fii_<ano>.zip` → `inf_mensal_fii_geral_<ano>.csv`:
    ISIN da cota → CNPJ do fundo (o informe mais recente de cada ISIN). Sem o arquivo do
    ano (janeiro), usa o do ano anterior.
  - `FI/CAD/DADOS/registro_fundo_classe.zip` → `registro_fundo.csv`: CNPJ → gestor e
    administrador (o registro "Em Funcionamento Normal" vence os outros).
- O segmento da CVM é autodeclarado e não bate com o mercado (Logística em fundo de
  papel); por isso só gestora e administrador saem daqui. Setor e segmento dos FIIs são
  da pessoa.
- Proteções: host fixo, sem cookies, proxy nem redirecionamento; ZIP até 40 MB baixado e
  cada CSV lido até 120 MB descomprimidos (contra ZIP-bomba), só o membro esperado; nomes
  limpos pelo domínio (controle e invisíveis recusados, até 80) e escritos com iniciais
  maiúsculas. Índice guardado por um dia; falha espera uma hora.
"""

import csv
import io
import re
import threading
import time
import zipfile
from collections.abc import Callable, Iterable, Iterator
from datetime import UTC, datetime
from typing import IO

import httpx

from carteira.adapters.market_data.b3_http import no_cookie_client
from carteira.domain.portfolio.profile import (
    MAX_ADMINISTRATOR,
    MAX_MANAGER,
    FundFetch,
    FundInfo,
    InvalidProfileError,
    clean_label,
)

BASE_URL = "https://dados.cvm.gov.br/dados"
MAX_ZIP_BYTES = 40_000_000
MAX_CSV_BYTES = 120_000_000
DOWNLOAD_TIMEOUT_SECONDS = 60.0
INDEX_SECONDS = 86_400.0
FAILURE_SECONDS = 3_600.0
_CODE = re.compile(r"[A-Z]{4}")
_FII_ISIN = re.compile(r"BR([A-Z]{4})CTF[A-Z0-9]{2}[0-9]")
_DIGITS = re.compile(r"\D")
_UPPER_WORDS = frozenset(
    {
        "XP",
        "BTG",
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
        "CM",
    }
)
_LOWER_WORDS = frozenset({"de", "da", "do", "das", "dos", "e"})

csv.field_size_limit(1_000_000)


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
    try:
        cleaned = clean_label(raw, limit)
    except InvalidProfileError:
        return None
    return pretty_name(cleaned) if cleaned else None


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
        self._index: dict[str, FundInfo] | None = None
        self._stored_at = 0.0

    def funds(self, codes: Iterable[str]) -> FundFetch:
        wanted = sorted({code for code in codes if _CODE.fullmatch(code)})
        index = self._current_index()
        if index is None:
            return FundFetch({}, wanted)
        found = {code: index[code] for code in wanted if code in index}
        return FundFetch(found, [code for code in wanted if code not in found])

    def _current_index(self) -> dict[str, FundInfo] | None:
        """O índice código → fundo, baixado no máximo uma vez por dia (uma busca por vez)."""
        with self._lock:
            age = self._clock() - self._stored_at
            ttl = INDEX_SECONDS if self._index else FAILURE_SECONDS
            if self._stored_at and age < ttl:
                return self._index or None
            try:
                self._index = self._build()
            except (_CvmError, httpx.HTTPError, zipfile.BadZipFile, csv.Error, UnicodeError):
                self._index = {}
            self._stored_at = self._clock()
            return self._index or None

    def _build(self) -> dict[str, FundInfo]:
        cnpj_by_code = self._codes()
        wanted = set(cnpj_by_code.values())
        people: dict[str, tuple[bool, FundInfo]] = {}
        for row in self._rows("FI/CAD/DADOS/registro_fundo_classe.zip", "registro_fundo.csv"):
            cnpj = _DIGITS.sub("", row.get("CNPJ_Fundo", ""))
            if cnpj not in wanted:
                continue
            active = row.get("Situacao", "") == "Em Funcionamento Normal"
            if cnpj in people and people[cnpj][0] and not active:
                continue
            info = FundInfo(
                manager=_name(row.get("Gestor", ""), MAX_MANAGER),
                administrator=_name(row.get("Administrador", ""), MAX_ADMINISTRATOR),
            )
            people[cnpj] = (active, info)
        return {code: people[cnpj][1] for code, cnpj in cnpj_by_code.items() if cnpj in people}

    def _codes(self) -> dict[str, str]:
        """Código de 4 letras do FII → CNPJ, pelo ISIN do informe mensal mais recente."""
        for year in (self._year(), self._year() - 1):
            path = f"FII/DOC/INF_MENSAL/DADOS/inf_mensal_fii_{year}.zip"
            try:
                rows = list(self._rows(path, f"inf_mensal_fii_geral_{year}.csv"))
            except _CvmError:
                continue
            latest: dict[str, tuple[str, str]] = {}
            for row in rows:
                found = _FII_ISIN.fullmatch(row.get("Codigo_ISIN", ""))
                if not found:
                    continue
                day = row.get("Data_Referencia", "")
                code = found.group(1)
                if code not in latest or day >= latest[code][0]:
                    latest[code] = (day, _DIGITS.sub("", row.get("CNPJ_Fundo_Classe", "")))
            if latest:
                return {code: cnpj for code, (_, cnpj) in latest.items() if cnpj}
        raise _CvmError("informe mensal")

    def _rows(self, path: str, member: str) -> Iterator[dict[str, str]]:
        archive = zipfile.ZipFile(io.BytesIO(self._download(path)))
        try:
            info = archive.getinfo(member)
        except KeyError:
            raise _CvmError("membro") from None
        if info.file_size > MAX_CSV_BYTES:
            raise _CvmError("tamanho")
        with archive.open(info) as raw:
            text = io.TextIOWrapper(
                io.BufferedReader(_Limited(raw, MAX_CSV_BYTES)), encoding="latin-1", newline=""
            )
            yield from csv.DictReader(text, delimiter=";")

    def _download(self, path: str) -> bytes:
        timeout = httpx.Timeout(DOWNLOAD_TIMEOUT_SECONDS, pool=2.0)
        url = f"{BASE_URL}/{path}"
        with self._client.stream("GET", url, timeout=timeout) as response:
            if response.status_code != httpx.codes.OK:
                raise _CvmError("http")
            declared = response.headers.get("content-length", "")
            if declared.isdigit() and int(declared) > MAX_ZIP_BYTES:
                raise _CvmError("tamanho")
            chunks: list[bytes] = []
            size = 0
            for chunk in response.iter_bytes():
                size += len(chunk)
                if size > MAX_ZIP_BYTES:
                    raise _CvmError("tamanho")
                chunks.append(chunk)
        return b"".join(chunks)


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
