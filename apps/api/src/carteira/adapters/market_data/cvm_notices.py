"""Comunicados das empresas e dos fundos pelos dados abertos da CVM (ADR 0060).

- `ipe_cia_aberta_<ano>.zip`: fatos relevantes, avisos aos acionistas, resultados,
  apresentações e assembleias das empresas, com assunto e link.
- `eventual_fi_<ano>.csv`: relatórios gerenciais, fatos relevantes, assembleias e ofertas de
  todos os fundos (FII, Fiagro, FI-Infra, ETF). Sem assunto: o título sai do tipo e do mês.
- Arquivos inteiros, uma vez por dia: nada da carteira sai. A CVM os atualiza cerca de uma vez
  por semana.
- Ficam os últimos `DAYS` dias; o arquivo do ano anterior só é lido enquanto faz falta.
- Só links da CVM e do Fundos.NET da B3, sempre em https; outro endereço é descartado.
"""

import re
import time
from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, date, datetime, timedelta

import httpx

from carteira.adapters.market_data.b3_http import no_cookie_client
from carteira.adapters.market_data.cvm_balances import company_codes
from carteira.adapters.market_data.cvm_files import (
    CvmError,
    CvmFiles,
    CvmMissingError,
    DailyIndex,
    cnpj_of,
)
from carteira.domain.portfolio.known_assets import FUND_CNPJS
from carteira.domain.portfolio.notices import (
    MAX_KEY,
    MAX_TITLE,
    MAX_URL,
    Notice,
    NoticeKind,
)

DAYS = 180
# O arquivo dos fundos passa de 40 MB no fim do ano.
MAX_FUND_CSV_BYTES = 120_000_000
_HOSTS = (
    "https://www.rad.cvm.gov.br/",
    "https://web.cvm.gov.br/",
    "https://sistemas.cvm.gov.br/",
    "https://fnet.bmfbovespa.com.br/",
)
_FNET_ID = re.compile(r"https://fnet\.bmfbovespa\.com\.br/fnet/publico/\w+\?id=([0-9]{1,12})")
_KEY = re.compile(r"[A-Za-z0-9._-]+")
# Categoria e tipo (vazio = qualquer) → o que é. O resto é papelada: fica de fora.
_COMPANY_KINDS = {
    ("Fato Relevante", ""): NoticeKind.RELEVANT,
    ("Aviso aos Acionistas", ""): NoticeKind.HOLDERS,
    ("Dados Econômico-Financeiros", "Press-release"): NoticeKind.RESULTS,
    ("Comunicado ao Mercado", "Apresentações a analistas/agentes do mercado"): (
        NoticeKind.PRESENTATION
    ),
    ("Comunicado ao Mercado", ""): NoticeKind.OTHER,
    ("Calendário de Eventos Corporativos", ""): NoticeKind.OTHER,
    ("Assembleia", "AGO"): NoticeKind.MEETING,
    ("Assembleia", "AGE"): NoticeKind.MEETING,
    ("Assembleia", "AGO/E"): NoticeKind.MEETING,
}
_CATEGORIES = tuple({category for category, _ in _COMPANY_KINDS})
# Da assembleia, a convocação e o que se decidiu; mapas e boletins de voto ficam de fora.
_MEETING_PAPERS = frozenset({"Edital de Convocação", "Ata", "Sumário das Decisões"})
_FUND_KINDS = {
    "FATO RELEV": (NoticeKind.RELEVANT, "Fato relevante"),
    "RELAT GERENCIAL": (NoticeKind.REPORT, "Relatório gerencial"),
    "AVISO MERCADO": (NoticeKind.OTHER, "Comunicado ao mercado"),
    "DEMONST CONTAB": (NoticeKind.RESULTS, "Demonstrações contábeis"),
    "DF ANUAL FII": (NoticeKind.RESULTS, "Demonstrações financeiras do ano"),
    "EDITAL AGO": (NoticeKind.MEETING, "Convocação de assembleia"),
    "AGO": (NoticeKind.MEETING, "Ata da assembleia"),
    "AGO PROPOST ADM": (NoticeKind.MEETING, "Proposta para a assembleia ordinária"),
    "AGE PROPOST ADM": (NoticeKind.MEETING, "Proposta para a assembleia extraordinária"),
    "AGO/AGE PROPADM": (NoticeKind.MEETING, "Proposta para a assembleia"),
    "AID": (NoticeKind.OFFER, "Início de oferta de cotas"),
    "AED": (NoticeKind.OFFER, "Encerramento de oferta de cotas"),
    "MIN PROSP DEF": (NoticeKind.OFFER, "Prospecto da oferta de cotas"),
}
_WITH_MONTH = frozenset({"RELAT GERENCIAL", "DEMONST CONTAB", "DF ANUAL FII"})


def _day(raw: str | None) -> date | None:
    try:
        return date.fromisoformat(raw or "")
    except ValueError:
        return None


def safe_url(raw: str | None) -> str | None:
    """O endereço em https de um dos sites oficiais; o do Fundos.NET abre em vez de baixar."""
    url = (raw or "").strip()
    if url.startswith("http://"):
        url = "https://" + url.removeprefix("http://")
    if found := _FNET_ID.fullmatch(url):
        number = found.group(1)
        return f"https://fnet.bmfbovespa.com.br/fnet/publico/exibirDocumento?id={number}&cvm=true"
    clean = url.isascii() and url.isprintable() and " " not in url
    return url if clean and url.startswith(_HOSTS) and len(url) <= MAX_URL else None


def _key(source: str, raw: str | None) -> str | None:
    text = (raw or "").strip()
    key = f"{source}-{text}"
    return key if _KEY.fullmatch(text) and len(key) <= MAX_KEY else None


def _company_kind(row: Mapping[str, str]) -> NoticeKind | None:
    category, kind = row.get("Categoria") or "", (row.get("Tipo") or "").strip()
    found = _COMPANY_KINDS.get((category, kind)) or _COMPANY_KINDS.get((category, ""))
    if found is NoticeKind.MEETING and row.get("Especie") not in _MEETING_PAPERS:
        return None
    return found


def _company_title(row: Mapping[str, str]) -> str:
    subject = " ".join((row.get("Assunto") or "").replace("||", "; ").split())
    label = (row.get("Categoria") or "").strip()
    if label == "Assembleia":
        label = f"{row.get('Especie')} ({row.get('Tipo')})"
        subject = f"{label}: {subject}" if subject else ""
    title = subject or label
    return title if len(title) <= MAX_TITLE else title[: MAX_TITLE - 1].rstrip() + "…"


def _meeting_day(kind: NoticeKind, reference: date | None, day: date) -> date | None:
    later = kind is NoticeKind.MEETING and reference is not None and reference > day
    return reference if later else None


def company_notice(row: Mapping[str, str]) -> Notice | None:
    kind, day = _company_kind(row), _day(row.get("Data_Entrega"))
    url, key = safe_url(row.get("Link_Download")), _key("ipe", row.get("Protocolo_Entrega"))
    if kind is None or day is None or url is None or key is None:
        return None
    event = _meeting_day(kind, _day(row.get("Data_Referencia")), day)
    return Notice(key, day, kind, _company_title(row), url, event)


def fund_notice(row: Mapping[str, str]) -> Notice | None:
    paper = (row.get("TP_DOC") or "").strip()
    known, day = _FUND_KINDS.get(paper), _day(row.get("DT_RECEB"))
    url = safe_url(row.get("LINK_ARQ"))
    key = _key("fundo", row.get("ID_DOC") or row.get("NM_ARQ"))
    if known is None or day is None or url is None or key is None:
        return None
    kind, title = known
    reference = _day(row.get("DT_COMPTC"))
    if paper in _WITH_MONTH and reference is not None:
        title = f"{title} ({reference:%m/%Y})"
    return Notice(key, day, kind, title, url, _meeting_day(kind, reference, day))


class CvmNoticeProvider:
    def __init__(
        self,
        client: httpx.Client | None = None,
        *,
        clock: Callable[[], float] = time.monotonic,
        today: Callable[[], date] = lambda: datetime.now(UTC).date(),
    ) -> None:
        self._client = no_cookie_client(client)
        self._clock = clock
        self._today = today
        self._index = DailyIndex("notices", self._build, clock)

    def notices(self) -> Mapping[str, tuple[Notice, ...]]:
        return self._index.current()

    def _build(self) -> dict[str, tuple[Notice, ...]]:
        files = CvmFiles(self._client, self._clock)
        today = self._today()
        since = today - timedelta(days=DAYS)
        year = today.year
        codes: dict[str, set[str]] = {}  # CNPJ → códigos
        companies = company_codes(files, year) or company_codes(files, year - 1)
        funds = {**FUND_CNPJS, **(files.fii_codes(year) or files.fii_codes(year - 1))}
        if not companies:
            raise CvmError("formulário cadastral")
        for code, cnpj in (*companies.items(), *funds.items()):
            codes.setdefault(cnpj, set()).add(code)
        found: dict[str, dict[str, Notice]] = {}
        for each in range(since.year, year + 1):
            for cnpj, notice in _year(files, each):
                if notice.day >= since:
                    for code in codes.get(cnpj, ()):
                        found.setdefault(code, {})[notice.key] = notice
        return {
            code: tuple(sorted(items.values(), key=lambda n: (n.day, n.key), reverse=True))
            for code, items in found.items()
        }


def _year(files: CvmFiles, year: int) -> Iterator[tuple[str, Notice]]:
    """Os dois arquivos do ano; em janeiro eles ainda podem não existir."""
    try:
        for row in files.rows(
            f"CIA_ABERTA/DOC/IPE/DADOS/ipe_cia_aberta_{year}.zip",
            f"ipe_cia_aberta_{year}.csv",
            keep=lambda line: any(category in line for category in _CATEGORIES),
        ):
            if notice := company_notice(row):
                yield cnpj_of(row.get("CNPJ_Companhia")), notice
    except CvmMissingError:
        pass
    try:
        for row in files.plain_rows(
            f"FI/DOC/EVENTUAL/DADOS/eventual_fi_{year}.csv",
            keep=lambda line: any(f";{paper};" in line for paper in _FUND_KINDS),
            limit=MAX_FUND_CSV_BYTES,
        ):
            if notice := fund_notice(row):
                yield cnpj_of(row.get("CNPJ_FUNDO_CLASSE")), notice
    except CvmMissingError:
        return
