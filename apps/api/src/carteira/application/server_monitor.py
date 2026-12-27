"""A central da Administração (ADR 0050): testar as fontes externas e a versão em uso."""

import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import httpx

# Endereços fixos e públicos, sem nada da pessoa. Basta o servidor responder.
SOURCES = (
    "https://sistemaswebb3-listados.b3.com.br/",
    "https://query1.finance.yahoo.com/",
    "https://api.bcb.gov.br/",
    "https://dados.cvm.gov.br/",
    "https://www.tesourotransparente.gov.br/",
    "https://api.pluggy.ai/",
)
_REFLOG = re.compile(r"^[0-9a-f]{40} ([0-9a-f]{40}) .*> (\d{1,12}) [+-]\d{4}(?:\t|$)")


@dataclass(frozen=True, slots=True)
class Revision:
    commit: str
    updated_at: datetime  # quando o projeto desta pasta mudou pela última vez


def check_sources(client: Callable[[], httpx.Client]) -> None:
    """Um pedido a cada fonte, ao mesmo tempo. O resultado fica na telemetria do cliente."""

    def reach(url: str) -> None:
        try:
            with client() as http, http.stream("GET", url):
                pass
        except httpx.HTTPError:
            return  # o transporte já anotou a falha

    with ThreadPoolExecutor(max_workers=len(SOURCES)) as pool:
        list(pool.map(reach, SOURCES))


def revision(start: Path) -> Revision | None:
    """O commit da pasta do projeto, pelo histórico local do git; `None` sem ele (Docker).

    Lê só o código do commit e a hora: a linha também traz o nome e o e-mail de quem mudou.
    """
    for folder in (start, *start.parents):
        log = folder / ".git" / "logs" / "HEAD"
        if not log.is_file():
            continue
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
        found = _REFLOG.match(lines[-1]) if lines else None
        if found is None:
            return None
        return Revision(found[1][:8], datetime.fromtimestamp(int(found[2]), UTC))
    return None
