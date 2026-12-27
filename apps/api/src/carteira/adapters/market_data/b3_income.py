"""Proventos anunciados pelas rotas JSON públicas do site da B3 (ADR 0011).

- Empresas: `listedCompaniesProxy/CompanyCall/GetListedSupplementCompany/<base64>`;
  fundos imobiliários: `fundsProxy/fundsCall/GetListedSupplementFunds/<base64>`. Os
  parâmetros vão em JSON codificado em base64 no caminho, como o próprio site faz.
- Rotas não documentadas: cada resposta é validada inteira. Qualquer coisa estranha
  (HTTP diferente de 200, não JSON, aninhamento fundo, campo fora do formato, data
  inexistente, valor absurdo, resposta grande) faz o código entrar em `failed`; a
  porta nunca lança.
- Só as linhas do escopo (ação, unit ou cota do próprio código, tipo conhecido, com
  pagamento) são validadas; o resto conta em `ignored` sem derrubar o código. Mais de
  `MAX_ITEMS` linhas numa resposta é falha.
- A mesma resposta traz desdobros, grupamentos e bonificações (`stockDividends`, ADR 0031),
  só o mais recente de cada tipo. `factor` é a porcentagem recebida (100 = dobra) e, no
  grupamento, o multiplicador (0,1 = dez viram uma). Entram os de 2000 em diante que
  entregam o próprio papel; um campo estranho neles põe o código só em `events_failed`.
- E as ofertas de subscrição (`subscriptions`, ADR 0048): preço, proporção e prazo. Só as que
  entregam o próprio papel; um campo estranho também põe o código em `events_failed`.
- Sai só o código de 4 caracteres (`PETR`, `B3SA`) de cada empresa ou fundo, no máximo
  `MAX_CODES` por busca, com prazo total (e cada chamada limitada ao que resta dele).
  Sem cookies (política que recusa todos), sem proxy do ambiente, sem redirecionamento,
  sem compressão (o limite de tamanho conta o que chega), User-Agent genérico.
- Cache por código (dado público, igual para todos): resposta boa vale `CACHE_SECONDS`,
  falha (inclusive 429) espera `FAILURE_SECONDS`. Cliques repetidos não voltam à B3.
  Uso pessoal e sem fins comerciais.
"""

import re
import time
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from fractions import Fraction

import httpx

from carteira.adapters.market_data.b3_http import (
    TimedCache,
    download,
    encoded,
    load_json,
    no_cookie_client,
)
from carteira.domain.income import IncomeKind
from carteira.domain.income_auto import Announcement, AnnouncementFetch, ticker_from_isin
from carteira.domain.ledger import CorporateEventKind
from carteira.domain.portfolio.event_prices import SubscriptionOffer
from carteira.domain.portfolio.event_search import PublicEvent, ex_after

_COMPANY_PATH = "/listedCompaniesProxy/CompanyCall/GetListedSupplementCompany/"
_FUND_PATH = "/fundsProxy/fundsCall/GetListedSupplementFunds/"
_FII_TYPE = 7
MAX_CODES = 100
MAX_PARALLEL = 4
TOTAL_DEADLINE_SECONDS = 45.0
MAX_RATE = Decimal(10) ** 6
MAX_ITEMS = 1000
MAX_EVENTS = 50  # por código; cada um refaz a posição do ativo
CACHE_SECONDS = 3600.0
FAILURE_SECONDS = 600.0
_CODE = re.compile(r"[A-Z][A-Z0-9]{3}")
_RATE = re.compile(r"\d{1,7}(,\d{1,12})?")
_THOUSANDS = re.compile(r"\d{1,3}(\.\d{3})+(,\d{1,12})?")  # "4.900,00000000000"
_DATE = re.compile(r"\d{2}/\d{2}/\d{4}")
_EARLIEST = date(2000, 1, 1)
_LATEST = date(2100, 1, 1)
_NO_DAY = ("", None, "31/12/9999")  # prazo ainda não marcado
_KINDS = {
    "DIVIDENDO": IncomeKind.DIVIDEND,
    "JRS CAP PROPRIO": IncomeKind.JCP,
    "RENDIMENTO": IncomeKind.FII_INCOME,
}
_EVENT_KINDS = {
    "BONIFICACAO": CorporateEventKind.BONUS,
    "DESDOBRAMENTO": CorporateEventKind.SPLIT,
    "GRUPAMENTO": CorporateEventKind.REVERSE_SPLIT,
}


class _InvalidAnswerError(ValueError):
    """Resposta fora do formato esperado: o código inteiro vira falha."""


def _day(raw: object, *, required: bool) -> date | None:
    if raw in ("", None) and not required:
        return None
    if not isinstance(raw, str) or not _DATE.fullmatch(raw):
        raise _InvalidAnswerError("data")
    try:
        day = datetime.strptime(raw, "%d/%m/%Y").date()  # noqa: DTZ007 - data de negócio, sem hora
    except ValueError:
        raise _InvalidAnswerError("data inexistente") from None
    if not _EARLIEST <= day < _LATEST:
        raise _InvalidAnswerError("data fora da faixa")
    return day


def _rate(raw: object) -> Decimal:
    if not isinstance(raw, str) or not _RATE.fullmatch(raw):
        raise _InvalidAnswerError("valor")
    try:
        value = Decimal(raw.replace(",", "."))
    except InvalidOperation:  # pragma: no cover - o formato já foi conferido
        raise _InvalidAnswerError("valor") from None
    if not 0 < value < MAX_RATE:
        raise _InvalidAnswerError("valor fora da faixa")
    return value


def _factor(raw: object) -> Fraction:
    """O fator de um evento; o desdobro grande vem com ponto de milhar."""
    if isinstance(raw, str) and _THOUSANDS.fullmatch(raw):
        raw = raw.replace(".", "")
    return Fraction(_rate(raw))


@dataclass(frozen=True, slots=True)
class _Found:
    announcements: list[Announcement]
    ignored: int
    events: list[PublicEvent] | None  # None: eventos fora do formato
    offers: list[SubscriptionOffer] | None


class B3IncomeProvider:
    def __init__(
        self, client: httpx.Client | None = None, *, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self._client = no_cookie_client(client)
        self._executor = ThreadPoolExecutor(max_workers=MAX_PARALLEL)
        self._clock = clock
        self._cache: TimedCache[tuple[str, bool], _Found] = TimedCache(
            ok_seconds=CACHE_SECONDS, failed_seconds=FAILURE_SECONDS, clock=clock
        )

    def announcements(self, *, companies: Iterable[str], funds: Iterable[str]) -> AnnouncementFetch:
        wanted = [(code, False) for code in sorted(set(companies))] + [
            (code, True) for code in sorted(set(funds))
        ]
        wanted = [(code, fund) for code, fund in wanted if _CODE.fullmatch(code)]
        over = [code for code, _ in wanted[MAX_CODES:]]
        deadline = self._clock() + TOTAL_DEADLINE_SECONDS
        results = list(
            self._executor.map(
                lambda pair: self._one(pair[0], fund=pair[1], deadline=deadline),
                wanted[:MAX_CODES],
            )
        )
        announcements: list[Announcement] = []
        failed: list[str] = list(over)
        ignored = 0
        events: list[PublicEvent] = []
        offers: list[SubscriptionOffer] = []
        events_failed: list[str] = []
        for (code, _), result in zip(wanted[:MAX_CODES], results, strict=True):
            if result is None:
                failed.append(code)
                continue
            announcements.extend(result.announcements)
            ignored += result.ignored
            if result.events is None or result.offers is None:
                events_failed.append(code)
            events.extend(result.events or [])
            offers.extend(result.offers or [])
        return AnnouncementFetch(
            announcements,
            sorted(failed),
            ignored,
            events=events,
            offers=offers,
            events_failed=sorted(events_failed),
        )

    def _one(self, code: str, *, fund: bool, deadline: float) -> _Found | None:
        fresh, found = self._cache.get((code, fund))
        if fresh:
            return found
        found = self._fetch(code, fund=fund, deadline=deadline)
        if found is None and self._clock() > deadline:
            return None  # prazo total estourado não é falha da B3: não guarda
        self._cache.put((code, fund), found)
        return found

    def _fetch(self, code: str, *, fund: bool, deadline: float) -> _Found | None:
        params: dict[str, object] = (
            {"cnpj": "0", "identifierFund": code, "typeFund": _FII_TYPE}
            if fund
            else {"issuingCompany": code, "language": "pt-br"}
        )
        path = (_FUND_PATH if fund else _COMPANY_PATH) + encoded(params)
        body = download(self._client, path, deadline=deadline, clock=self._clock)
        if body is None:
            return None
        try:
            return _parse(body, code)
        except (_InvalidAnswerError, ValueError, RecursionError):
            return None


def _parse(body: bytes, code: str) -> _Found:
    data = load_json(body)
    if not isinstance(data, dict):
        raise _InvalidAnswerError("estrutura")
    items = data.get("cashDividends") or []
    if not isinstance(items, list) or len(items) > MAX_ITEMS:
        raise _InvalidAnswerError("lista")
    found: dict[str, Announcement] = {}
    ignored = 0
    for raw in items:
        if not isinstance(raw, dict):
            raise _InvalidAnswerError("item")
        isin = raw.get("assetIssued")
        ticker = ticker_from_isin(isin) if isinstance(isin, str) else None
        kind = _KINDS.get(str(raw.get("label", "")).strip().upper())
        if ticker is None or not ticker.startswith(code) or kind is None:
            ignored += 1  # fora do escopo: nem é validado
            continue
        pay = _day(raw.get("paymentDate"), required=False)
        if pay is None:
            ignored += 1  # anunciado sem data de pagamento ainda
            continue
        com = _day(raw.get("lastDatePrior"), required=True)
        rate = _rate(raw.get("rate"))
        approved = _day(raw.get("approvedOn"), required=False)
        if com is None or com > pay:
            raise _InvalidAnswerError("data com depois do pagamento")
        normalized = format(rate.normalize(), "f")
        ref = f"{isin}|{com.isoformat()}|{pay.isoformat()}|{kind.value}|{normalized}"
        found[ref] = Announcement(ticker, kind, rate, com, pay, approved, ref)
    return _Found(
        list(found.values()),
        ignored,
        _events(data.get("stockDividends"), code),
        _offers(data.get("subscriptions"), code),
    )


def _before_2000(raw: object) -> bool:
    """Data bem formada de antes do que o app guarda: evento antigo, não resposta estranha."""
    return isinstance(raw, str) and _DATE.fullmatch(raw) is not None and raw[-4:] < "2000"


def _events(raw_items: object, code: str) -> list[PublicEvent] | None:
    """Os eventos do papel; `None` se algum do escopo vier fora do formato."""
    items = raw_items or []
    if not isinstance(items, list) or len(items) > MAX_ITEMS:
        return None
    found: dict[tuple[str, date, CorporateEventKind], PublicEvent] = {}
    try:
        for raw in items:
            if not isinstance(raw, dict):
                return None
            isin = raw.get("isinCode")
            ticker = ticker_from_isin(isin) if isinstance(isin, str) else None
            kind = _EVENT_KINDS.get(str(raw.get("label", "")).strip().upper())
            # Bonificação paga em outro papel (ON que recebe PN) não muda a posição deste.
            own = raw.get("assetIssued") == isin
            if ticker is None or not ticker.startswith(code) or kind is None or not own:
                continue
            if _before_2000(raw.get("lastDatePrior")):
                continue
            com = _day(raw.get("lastDatePrior"), required=True)
            factor = _factor(raw.get("factor"))
            ratio = factor if kind is CorporateEventKind.REVERSE_SPLIT else 1 + factor / 100
            if com is None or (kind is CorporateEventKind.REVERSE_SPLIT and ratio >= 1):
                return None
            found[(ticker, com, kind)] = PublicEvent(ticker, ex_after(com), ratio, kind, sure=True)
    except _InvalidAnswerError:
        return None
    return list(found.values()) if len(found) <= MAX_EVENTS else None


def _offers(raw_items: object, code: str) -> list[SubscriptionOffer] | None:
    """As ofertas do papel; `None` se alguma do escopo vier fora do formato."""
    items = raw_items or []
    if not isinstance(items, list) or len(items) > MAX_ITEMS:
        return None
    found: dict[tuple[str, date, date], SubscriptionOffer] = {}
    try:
        for raw in items:
            if not isinstance(raw, dict):
                return None
            isin = raw.get("isinCode")
            ticker = ticker_from_isin(isin) if isinstance(isin, str) else None
            label = str(raw.get("label", "")).strip().upper()
            # Oferta de outro papel (ON com direito a bônus ou debênture) não vira esta posição.
            own = raw.get("assetIssued") == isin
            if ticker is None or not ticker.startswith(code) or label != "SUBSCRICAO" or not own:
                continue
            if _before_2000(raw.get("lastDatePrior")) or raw.get("subscriptionDate") in _NO_DAY:
                continue
            com = _day(raw.get("lastDatePrior"), required=True)
            last = _day(raw.get("subscriptionDate"), required=True)
            if com is None or last is None or last < com:
                return None
            price, percentage = _rate(raw.get("priceUnit")), _rate(raw.get("percentage"))
            found[(ticker, com, last)] = SubscriptionOffer(ticker, com, price, percentage, last)
    except _InvalidAnswerError:
        return None
    return list(found.values()) if len(found) <= MAX_EVENTS else None
