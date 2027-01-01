"""Arquivos públicos da CVM (dados.cvm.gov.br), comum ao cadastro e aos informes dos FIIs.

- Baixados **inteiros**: nada da carteira sai do computador, nem os códigos.
- Host fixo, User-Agent genérico, sem cookies, proxy nem redirecionamento; ZIP até 40 MB com
  prazo total de 120 s para todos os arquivos de uma leitura (não só por operação); cada CSV
  lido em streaming até 60 MB descomprimidos com teto na leitura (contra ZIP-bomba), só o
  membro esperado.
- `fii_codes`: código de 4 letras do FII → CNPJ, pelo ISIN do informe mensal. Há fundos
  pequenos que declaram o ISIN de outro (TRXF aparecia em dois CNPJs): vale o negociado em
  bolsa, depois o de mais cotistas, depois o informe mais recente.
- `limit` maior só nos balanços (`cvm_balances.py`): o patrimônio de todas as empresas passa de
  60 MB.
- `DailyIndex`: um índice pronto por dia; falha espera uma hora e nunca apaga um índice bom.
  Uma atualização por vez: quem chega durante o download recebe o anterior, ou espera se for
  o primeiro do processo.
"""

import csv
import io
import logging
import re
import threading
import zipfile
import zlib
from collections.abc import Callable, Iterator, Mapping
from itertools import chain, islice
from typing import IO

import httpx

from carteira.adapters.market_data.b3_http import HEADERS

logger = logging.getLogger(__name__)

BASE_URL = "https://dados.cvm.gov.br/dados"
MAX_ZIP_BYTES = 40_000_000
MAX_CSV_BYTES = 60_000_000
MAX_ROWS = 1_000_000
DOWNLOAD_TIMEOUT_SECONDS = 60.0
TOTAL_DEADLINE_SECONDS = 120.0
INDEX_SECONDS = 86_400.0
FAILURE_SECONDS = 3_600.0
FIRST_WAIT_SECONDS = 30.0  # sem índice nenhum, quem chega espera o download em andamento
_MAX_INT_DIGITS = 9
# O informe do FATN11 traz o ISIN sem os três últimos caracteres.
_FII_ISIN = re.compile(r"BR([A-Z]{4})CTF(?:[A-Z0-9]{2}[0-9])?")
# Pontuação fora; letras ficam (CNPJ alfanumérico, IN RFB 2.229/2024).
_NOT_CNPJ = re.compile(r"[^0-9A-Z]")


class CvmError(ValueError):
    """Arquivo da CVM ausente ou fora do formato."""


class CvmMissingError(CvmError):
    """Ainda não publicado (404) ou sem a parte esperada: vale o do ano anterior. As outras
    falhas não: o índice de ontem é melhor que um montado pela metade."""


def cnpj_of(raw: str | None) -> str:
    return _NOT_CNPJ.sub("", (raw or "").upper())


def whole_number(raw: str | None) -> int | None:
    text = raw or ""
    valid = text.isascii() and text.isdigit() and len(text) <= _MAX_INT_DIGITS
    return int(text) if valid else None


def monthly_path(year: int) -> str:
    return f"FII/DOC/INF_MENSAL/DADOS/inf_mensal_fii_{year}.zip"


def _rank(
    best: dict[str, tuple[tuple[bool, int, str], str]],
    row: Mapping[str, str],
    holders: Mapping[str, int],
) -> None:
    """Troca o CNPJ do código da linha se ele for melhor que o já visto."""
    found = _FII_ISIN.fullmatch(row.get("Codigo_ISIN") or "")
    cnpj = cnpj_of(row.get("CNPJ_Fundo_Classe"))
    if not found or not cnpj:
        return
    rank = (
        row.get("Mercado_Negociacao_Bolsa") == "S",
        holders.get(cnpj, 0),
        row.get("Data_Referencia") or "",
    )
    code = found.group(1)
    if code not in best or rank >= best[code][0]:
        best[code] = (rank, cnpj)


class CvmFiles:
    """Uma leitura: o prazo é um só e cada ZIP é baixado uma vez."""

    def __init__(self, client: httpx.Client, clock: Callable[[], float]) -> None:
        self._client = client
        self._clock = clock
        self._deadline = clock() + TOTAL_DEADLINE_SECONDS
        self._zips: dict[str, bytes] = {}

    def rows(
        self,
        path: str,
        member: str,
        *,
        keep: Callable[[str], bool] | None = None,
        limit: int = MAX_CSV_BYTES,
    ) -> Iterator[dict[str, str]]:
        """Linhas do CSV dentro do ZIP, em streaming: quem chama não deve guardar todas.
        `keep` descarta a linha crua antes de separar os campos (arquivos grandes).
        Arquivo estragado é `CvmError`; o que ainda não existe, `CvmMissingError`."""
        try:
            yield from self._rows(path, member, keep, limit)
        except (zipfile.BadZipFile, zlib.error, csv.Error, EOFError, NotImplementedError):
            raise CvmError("arquivo") from None

    def _rows(
        self, path: str, member: str, keep: Callable[[str], bool] | None, limit: int
    ) -> Iterator[dict[str, str]]:
        if path not in self._zips:
            self._zips[path] = self._download(path)
        with zipfile.ZipFile(io.BytesIO(self._zips[path])) as archive:
            try:
                info = archive.getinfo(member)
            except KeyError:
                raise CvmMissingError("membro") from None
            if info.file_size > limit:
                raise CvmError("tamanho")
            with archive.open(info) as raw:
                text = io.TextIOWrapper(
                    io.BufferedReader(_Limited(raw, limit)),
                    encoding="latin-1",
                    newline="",
                )
                lines = text if keep is None else chain(islice(text, 1), filter(keep, text))
                yield from islice(csv.DictReader(lines, delimiter=";"), MAX_ROWS)

    def plain_rows(
        self, path: str, *, keep: Callable[[str], bool], limit: int
    ) -> Iterator[dict[str, str]]:
        """Linhas de um CSV publicado sem ZIP, com as mesmas travas; não fica guardado."""
        try:
            body = io.BytesIO(self._download(path, limit))
            text = io.TextIOWrapper(body, encoding="latin-1", newline="")
            lines = chain(islice(text, 1), filter(keep, text))
            yield from islice(csv.DictReader(lines, delimiter=";"), MAX_ROWS)
        except csv.Error:
            raise CvmError("arquivo") from None

    def fii_codes(self, year: int) -> dict[str, str]:
        """Código do FII → CNPJ no informe do ano; vazio sem o arquivo."""
        path = monthly_path(year)
        holders = self._holders(path, year)
        best: dict[str, tuple[tuple[bool, int, str], str]] = {}
        try:
            for row in self.rows(path, f"inf_mensal_fii_geral_{year}.csv"):
                _rank(best, row, holders)
        except CvmMissingError:
            return {}
        return {code: cnpj for code, (_, cnpj) in best.items()}

    def _holders(self, path: str, year: int) -> dict[str, int]:
        """CNPJ → o maior número de cotistas do ano (só para o desempate)."""
        most: dict[str, int] = {}
        try:
            for row in self.rows(path, f"inf_mensal_fii_complemento_{year}.csv"):
                cnpj = cnpj_of(row.get("CNPJ_Fundo_Classe"))
                holders = whole_number(row.get("Total_Numero_Cotistas")) or 0
                most[cnpj] = max(most.get(cnpj, 0), holders)
        except CvmMissingError:
            return {}
        return most

    def _download(self, path: str, limit: int = MAX_ZIP_BYTES) -> bytes:
        remaining = self._deadline - self._clock()
        if remaining <= 0:
            raise CvmError("prazo")
        timeout = httpx.Timeout(min(DOWNLOAD_TIMEOUT_SECONDS, remaining), pool=2.0)
        url = f"{BASE_URL}/{path}"
        body = bytearray()
        headers = {"User-Agent": HEADERS["User-Agent"]}
        with self._client.stream("GET", url, headers=headers, timeout=timeout) as response:
            if response.status_code == httpx.codes.NOT_FOUND:
                raise CvmMissingError("http")
            if response.status_code != httpx.codes.OK:
                raise CvmError("http")
            declared = response.headers.get("content-length", "")
            if declared.isdigit() and int(declared) > limit:
                raise CvmError("tamanho")
            for chunk in response.iter_bytes():
                body += chunk
                if len(body) > limit:
                    raise CvmError("tamanho")
                if self._clock() > self._deadline:
                    raise CvmError("prazo")
        return bytes(body)


class DailyIndex[V]:
    """Guarda por um dia o índice que `build` monta."""

    def __init__(
        self, name: str, build: Callable[[], Mapping[str, V]], clock: Callable[[], float]
    ) -> None:
        self._name = name
        self._build = build
        self._clock = clock
        self._lock = threading.Lock()
        self._index: Mapping[str, V] = {}
        self._stored_at = 0.0
        self._failed_at = 0.0

    def _fresh(self) -> bool:
        now = self._clock()
        if self._index and now - self._stored_at < INDEX_SECONDS:
            return True
        return bool(self._failed_at) and now - self._failed_at < FAILURE_SECONDS

    def current(self) -> Mapping[str, V]:
        if self._fresh():
            return self._index
        # Outra busca está baixando: serve o anterior, sem fila. Sem nenhum ainda, espera por
        # ela: duas partes da mesma tela pedem juntas, e a segunda diria "indisponível".
        if not self._lock.acquire(timeout=0 if self._index else FIRST_WAIT_SECONDS):
            return self._index
        try:
            if self._fresh():
                return self._index
            try:
                built = self._build()
            except Exception as exc:
                logger.warning("cvm %s index failed: %s", self._name, type(exc).__name__)
                self._failed_at = self._clock()
                return self._index  # falha não apaga o índice bom
            if built:
                self._index, self._stored_at, self._failed_at = built, self._clock(), 0.0
            else:
                self._failed_at = self._clock()
            return self._index
        finally:
            self._lock.release()


class _Limited(io.RawIOBase):
    """Leitura descomprimida com teto (o tamanho declarado no ZIP pode mentir)."""

    def __init__(self, inner: IO[bytes], limit: int) -> None:
        self._inner = inner
        self._left = limit

    def readable(self) -> bool:
        return True

    def readinto(self, buffer: bytearray | memoryview) -> int:  # type: ignore[override]
        if self._left <= 0:
            raise CvmError("tamanho")
        data = self._inner.read(min(len(buffer), self._left))
        self._left -= len(data)
        buffer[: len(data)] = data
        return len(data)
