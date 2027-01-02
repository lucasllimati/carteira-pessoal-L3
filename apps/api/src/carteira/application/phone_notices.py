"""O que avisar no celular (ADR 0038): DARF e fatura perto de vencer, e os ativos acompanhados
que chegaram ao preço teto ou ao P/VP que a pessoa definiu. Mais a garantia perto de acabar, o
dia de cobrar quem deve, o motivo de compra para reler, o fechamento do mês, o backup atrasado,
o banco que precisa renovar a autorização (Open Finance: só pergunta, não traz lançamentos)
o evento da B3 que espera confirmação e a subscrição aberta (ADR 0048), e, na hora, cada entrada
na conta.

Uma conferência por dia. Cada aviso tem uma chave e sai uma vez só: três dias antes, no dia e
logo depois de vencer; o preço, uma vez por mês; a cobrança, toda semana até receber, adiar ou
desistir; a falta de dinheiro, uma vez por semana. O texto não leva nomes nem valores, porque
aparece com o celular bloqueado: quem deve e quanto só entram se a pessoa ligar a opção em Conta,
e aí ficam cifrados (`Notice.detail`).
"""

import logging
import re
import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from decimal import ROUND_HALF_UP, Decimal, localcontext
from typing import Protocol

from sqlalchemy.orm import Session, sessionmaker

from carteira.adapters.connectors.pluggy.client import BankSource
from carteira.adapters.persistence.db import transaction
from carteira.adapters.persistence.finance import FinanceRepository
from carteira.adapters.persistence.models import PriceAlertRow, PurchaseReasonRow
from carteira.adapters.persistence.phones import PhoneRepository
from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.price_alerts import PriceAlertRepository
from carteira.adapters.persistence.reasons import PurchaseReasonRepository
from carteira.adapters.persistence.repositories import (
    AssetRepository,
    AuditRepository,
    LedgerRepository,
    TaxRepository,
    UserRepository,
    WatchlistRepository,
)
from carteira.adapters.push import Delivery
from carteira.application import watchlist
from carteira.application.darf_payments import DarfStatus, darf_status, payments_by_month
from carteira.application.event_search import Feeds, waiting
from carteira.application.finance.bank import check_consents
from carteira.application.finance.cards import invoice
from carteira.application.finance.cash import cash
from carteira.application.finance.context import Finance
from carteira.application.finance.payables import to_pay
from carteira.application.finance.receivables import reminders
from carteira.application.finance.recurring import month_occurrences, with_missing
from carteira.application.finance.warranties import list_warranties
from carteira.application.price_alerts import DOLLAR, reached
from carteira.application.tax import tax_report
from carteira.core.crypto import DecryptionError, Keys
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError
from carteira.domain.market import Quote, QuoteProvider, UsdRateProvider
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency
from carteira.domain.portfolio.company_report import CompanyReportProvider, shares_in
from carteira.domain.portfolio.event_prices import OpenOffer
from carteira.domain.portfolio.fund_report import FundReportProvider

logger = logging.getLogger(__name__)

MAX_DEVICES = 10
START = time(9)  # antes disso ninguém quer o celular tocando
RECENT = timedelta(hours=36)
TEST_KEY = "test"
_BEFORE, _AFTER = 3, 5  # dias antes e depois do vencimento
_KEEP = timedelta(days=180)
_MONTH_DAYS = 5
_BACKUP_DAYS = 7
_STATEMENT_DAYS = 10  # o extrato do mês fechado; o mesmo prazo do lembrete no site
_WARRANTY_DAYS = 30
_CASH_DAYS = 7  # quanto antes avisar que vai faltar dinheiro
_MISSING_DAYS = 10  # depois disso a pessoa já sabe, ou o cadastro está velho
DETAIL = "phone_notices.detail"
_DETAIL_ITEMS, _DETAIL_MAX = 3, 160
_STALE_QUOTE = timedelta(days=7)  # a mesma regra das telas
MONTH_NAMES = (
    "janeiro",
    "fevereiro",
    "março",
    "abril",
    "maio",
    "junho",
    "julho",
    "agosto",
    "setembro",
    "outubro",
    "novembro",
    "dezembro",
)
_CENT = Decimal("0.01")
_FUND = re.compile(r"([A-Z]{4})11B?")
_SHARE = re.compile(r"([A-Z][A-Z0-9]{3})[0-9]{1,2}")


@dataclass(frozen=True, slots=True)
class Notice:
    key: str
    title: str
    url: str
    detail: bytes | None = None  # o texto com nomes e valores, cifrado; só se a pessoa quis


def money(value: Decimal, currency: Currency = Currency.BRL) -> str:
    text = f"{value:,.2f}".translate(str.maketrans(",.", ".,"))
    return f"{'R$' if currency is Currency.BRL else currency.value} {text}"


def month_notice(today: date) -> Notice | None:
    """O Fechamento do mês que acabou, nos primeiros dias do seguinte."""
    if today.day > _MONTH_DAYS:
        return None
    past = YearMonth.from_date(today).shift(-1)
    name = MONTH_NAMES[past.month - 1]
    return Notice(f"month:{past}", f"O fechamento de {name} está pronto", "/fechamento")


def backup_notice(last: datetime | None, now: datetime) -> Notice | None:
    """A cópia de segurança passou de uma semana (a mesma regra da faixa na Visão geral)."""
    if last is not None and (now - last).days <= _BACKUP_DAYS:
        return None
    year, week, _ = now.isocalendar()
    return Notice(f"backup:{year}-{week:02d}", "O backup da Carteira está atrasado", "/")


def login_notice(label: str | None, now: datetime) -> Notice:
    where = f" pelo {label}" if label else ""
    return Notice(
        f"login:{now:%Y-%m-%dT%H:%M:%S}", f"Entraram na sua conta{where} às {now:%H:%M}", "/conta"
    )


class Sender(Protocol):
    def send(self, endpoint: str) -> Delivery: ...


@dataclass(frozen=True, slots=True)
class Prices:
    """De onde vêm os preços e os balanços, só para quem pediu os avisos de preço."""

    quotes: QuoteProvider
    funds: FundReportProvider
    companies: CompanyReportProvider
    dollar: UsdRateProvider | None = None  # PTAX, só para quem pediu o aviso do dólar
    events: Feeds | None = None  # eventos da B3: manda os códigos, como os avisos de preço


def dollar_notice(limit: Decimal, rates: Mapping[date, Decimal], today: date) -> Notice | None:
    """O último dólar publicado (PTAX de venda) chegou ao valor pedido: uma vez por mês e por
    valor. O limite não é segredo, mas a tela bloqueada não precisa dele."""
    if not rates:
        return None
    day = max(rates)
    if rates[day] > limit:
        return None
    return Notice(
        f"dollar:{limit.normalize():f}:{YearMonth.from_date(today)}",
        f"O dólar chegou ao valor que você marcou ({day:%d/%m})",
        "/patrimonio",
    )


def event_notices(pending: int, offers: Sequence[OpenOffer], today: date) -> list[Notice]:
    """Os eventos a confirmar, uma vez por semana, e cada subscrição aberta, uma vez."""
    found = []
    if pending:
        year, week, _ = today.isocalendar()
        found.append(
            Notice(
                f"events:{year}-{week:02d}",
                "Há evento da B3 para você confirmar na carteira",
                "/lancamentos#eventos",
            )
        )
    seen = {(item.offer.ticker, item.offer.last_day) for item in offers}
    found += [
        Notice(
            f"offer:{ticker}:{last}",
            f"Subscrição de {ticker} aberta até {last:%d/%m} na B3",
            "/lancamentos#eventos",
        )
        for ticker, last in sorted(seen)
    ]
    return found


def _due(key: str, name: str, due: date, today: date, url: str) -> Notice | None:
    days = (due - today).days
    if not -_AFTER <= days <= _BEFORE:
        return None
    if days < 0:
        return Notice(f"{key}:late", f"{name} venceu em {due:%d/%m}", url)
    if days == 0:
        return Notice(f"{key}:today", f"{name} vence hoje", url)
    when = "amanhã" if days == 1 else f"em {days} dias"
    return Notice(f"{key}:soon", f"{name} vence {when}", url)


def _darfs(session: Session, user_id: uuid.UUID, today: date) -> list[Notice]:
    tax = TaxRepository(session)
    main = PortfolioRepository(session).main(user_id).id  # o imposto é o da principal (ADR 0009)
    report = tax_report(LedgerRepository(session, main), AssetRepository(session), tax, user_id)
    payments = payments_by_month(tax, user_id)
    found: list[Notice | None] = []
    for item in report.months:
        status = darf_status(item.darf.amount, item.due_date, payments.get(item.month), today)
        if item.due_date is None or status not in {DarfStatus.DUE, DarfStatus.OVERDUE}:
            continue
        name = f"DARF de {item.month.month:02d}/{item.month.year}"
        found.append(_due(f"darf:{item.month}", name, item.due_date, today, "/imposto"))
    return [notice for notice in found if notice]


def _finance(session: Session, keys: Keys, user_id: uuid.UUID) -> Finance:
    return Finance(
        FinanceRepository(session), UserRepository(session), AuditRepository(session), keys, user_id
    )


def _warranties(session: Session, keys: Keys, user_id: uuid.UUID, today: date) -> list[Notice]:
    """Uma vez por garantia, a partir de 30 dias antes de acabar."""
    return [
        Notice(
            f"warranty:{item.id}:{item.data.ends_on}",
            f"A garantia de {item.data.name} acaba em {item.data.ends_on:%d/%m}",
            "/financas?aba=garantias",
        )
        for item in list_warranties(_finance(session, keys, user_id))
        if 0 <= (item.data.ends_on - today).days <= _WARRANTY_DAYS
    ]


def _detail(fin: Finance, text: str) -> bytes | None:
    """O texto com nomes e valores, só para quem ligou a opção; cifrado como o resto."""
    user = fin.users.get(fin.user_id)
    if user is None or not user.notice_details:
        return None
    short = text if len(text) <= _DETAIL_MAX else f"{text[: _DETAIL_MAX - 1]}…"
    return fin.seal(DETAIL, short)


def _receivables(session: Session, keys: Keys, user_id: uuid.UUID, today: date) -> list[Notice]:
    """Um por semana e dia de lembrete, até a pessoa receber, adiar ou desistir."""
    fin = _finance(session, keys, user_id)
    found = []
    for reminder in reminders(fin, today):
        listed = [
            f"{who}, {money(amount, currency)} (desde {since:%d/%m})"
            for who, amount, currency, since in reminder.items[:_DETAIL_ITEMS]
        ]
        more = len(reminder.items) - len(listed)
        text = f"Cobrar {'; '.join(listed)}{f' e mais {more}' if more else ''}"
        found.append(
            Notice(
                f"receivable:{reminder.day}",
                "Lembrete: você tem dinheiro a receber para cobrar",
                "/financas?aba=receber",
                _detail(fin, text),
            )
        )
    return found


def _payables(session: Session, keys: Keys, user_id: uuid.UUID, today: date) -> list[Notice]:
    """Um por semana, até a pessoa pagar ou mudar o dia."""
    fin = _finance(session, keys, user_id)
    items = to_pay(fin, today)
    if not items:
        return []
    listed = [f"{i.who}, {money(i.amount, Currency.BRL)}" for i in items[:_DETAIL_ITEMS]]
    more = len(items) - len(listed)
    year, week, _ = today.isocalendar()
    return [
        Notice(
            f"payable:{year}-{week:02d}",
            "Lembrete: você tem dinheiro a devolver para alguém",
            "/financas?aba=receber",
            _detail(fin, f"Pagar {'; '.join(listed)}{f' e mais {more}' if more else ''}"),
        )
    ]


def _cash(session: Session, keys: Keys, user_id: uuid.UUID, today: date) -> list[Notice]:
    """Vai faltar dinheiro nos próximos dias, pelo que já está marcado."""
    fin = _finance(session, keys, user_id)
    if (found := cash(fin, today, _CASH_DAYS)) is None:
        return []
    ahead = found.ahead
    # Já no vermelho hoje: a pessoa sabe, ou o saldo do app está errado.
    if ahead.short_on is None or ahead.short_on == today:
        return []
    year, week, _ = today.isocalendar()
    return [
        Notice(
            f"cash:{year}-{week:02d}",
            f"Pode faltar dinheiro na conta em {ahead.short_on:%d/%m}",
            "/financas?aba=saldo",
            _detail(fin, f"Faltam {money(ahead.missing)} na conta até {ahead.short_on:%d/%m}"),
        )
    ]


def _missing_bills(session: Session, keys: Keys, user_id: uuid.UUID, today: date) -> list[Notice]:
    """A conta de sempre que não apareceu no extrato: um aviso por conta e mês."""
    fin = _finance(session, keys, user_id)
    since = today - timedelta(days=_MISSING_DAYS)
    months = sorted({YearMonth.from_date(since), YearMonth.from_date(today)})
    found = []
    for month in months:
        for item in with_missing(fin, month_occurrences(fin, month), today):
            if not item.missing or item.on < since:
                continue
            what = "Uma conta fixa" if item.amount < 0 else "Um valor que você recebe sempre"
            found.append(
                Notice(
                    f"bill:{item.recurring_id}:{month}",
                    f"{what} não apareceu no extrato",
                    "/financas?aba=lancamentos",
                    _detail(fin, f"{item.description}: era para {item.on:%d/%m} e não apareceu"),
                )
            )
    return found


def _banks(
    session: Session, keys: Keys, user_id: uuid.UUID, today: date, source: BankSource | None
) -> list[Notice]:
    """A autorização de um banco acabou ou acaba em até uma semana (Open Finance). Um por
    semana; o nome do banco só vai no texto de quem ligou os detalhes."""
    if source is None:
        return []
    fin = _finance(session, keys, user_id)
    year, week, _ = today.isocalendar()
    found = check_consents(fin, source, today)
    over = [item.bank for item in found if item.ends is None]
    soon = [item for item in found if item.ends is not None]
    notices = []
    if over:
        notices.append(
            Notice(
                f"bank:{year}-{week:02d}",
                "Um banco parou de atualizar: renove a autorização",
                "/financas?aba=bancos",
                _detail(fin, f"Renove na Pluggy: {', '.join(over)}"),
            )
        )
    for item in soon:
        notices.append(
            Notice(
                f"bank:{item.ends}",
                f"A autorização de um banco acaba em {item.ends:%d/%m}",
                "/financas?aba=bancos",
                _detail(fin, f"{item.bank}: renove na Pluggy até {item.ends:%d/%m}"),
            )
        )
    return notices


def _reason_text(row: PurchaseReasonRow) -> str:
    if row.state == "waiting":
        return f"A espera acabou: ainda quer decidir sobre {row.ticker}?"
    if row.state == "done" and row.action == "buy":
        return f"Hora de reler por que você comprou {row.ticker}"
    return f"Hora de rever a sua decisão sobre {row.ticker}"


def _reasons(session: Session, user_id: uuid.UUID, today: date) -> list[Notice]:
    return [
        Notice(
            f"reason:{row.id}:{row.reread_on}",
            _reason_text(row),
            "/decisoes",
        )
        for row in PurchaseReasonRepository(session).list_for(user_id)
        if row.reread_on <= today
    ]


def _statement(session: Session, user_id: uuid.UUID, today: date) -> list[Notice]:
    """No começo do mês, o extrato da B3 do mês que fechou, só para quem já importou um."""
    if today.day > _STATEMENT_DAYS:
        return []
    last = LedgerRepository(session, None).last_b3_import(user_id)
    if last is None or last.date() >= today.replace(day=1):
        return []
    past = YearMonth.from_date(today).shift(-1)
    return [
        Notice(
            f"statement:{past}",
            f"Baixe o extrato da B3 desde {last:%d/%m} e importe na Carteira",
            "/importar",
        )
    ]


def _invoices(session: Session, keys: Keys, user_id: uuid.UUID, today: date) -> list[Notice]:
    fin = _finance(session, keys, user_id)
    months = sorted(
        {YearMonth.from_date(today + timedelta(days=shift)) for shift in (-_AFTER, 0, _BEFORE)}
    )
    found: list[Notice | None] = []
    for card in fin.repo.accounts(user_id):
        if card.kind != "credit_card" or card.is_archived:
            continue
        for month in months:
            item = invoice(fin, card.id, month.year, month.month, today)
            if item.total > item.paid:
                name = f"Fatura {card.name[:60]}"
                found.append(_due(f"invoice:{card.id}:{month}", name, item.due, today, "/financas"))
    return [notice for notice in found if notice]


def due_notices(
    session: Session,
    keys: Keys,
    user_id: uuid.UUID,
    today: date,
    banks: BankSource | None = None,
) -> list[Notice]:
    """DARF, faturas, garantias, bancos e motivos a reler. Uma que não fecha não cala a outra."""
    sources: tuple[Callable[[], list[Notice]], ...] = (
        lambda: _darfs(session, user_id, today),
        lambda: _invoices(session, keys, user_id, today),
        lambda: _warranties(session, keys, user_id, today),
        lambda: _receivables(session, keys, user_id, today),
        lambda: _payables(session, keys, user_id, today),
        lambda: _cash(session, keys, user_id, today),
        lambda: _missing_bills(session, keys, user_id, today),
        lambda: _reasons(session, user_id, today),
        lambda: _statement(session, user_id, today),
        lambda: _banks(session, keys, user_id, today, banks),
    )
    found: list[Notice] = []
    for source in sources:
        try:
            found += source()
        except (DomainError, ArithmeticError, DecryptionError) as exc:
            logger.warning("notice source failed error=%s", type(exc).__name__)
    return found


def _book_values(codes: Sequence[str], prices: Prices) -> dict[str, Decimal]:
    """Valor patrimonial por cota ou por ação; o fundo manda, como nas telas."""
    if not codes:
        return {}
    funds, companies = prices.funds.reports(), prices.companies.reports()
    found: dict[str, Decimal] = {}
    for code in codes:
        fund, share, shares = _FUND.fullmatch(code), _SHARE.fullmatch(code), shares_in(code)
        if fund and (report := funds.get(fund.group(1))):
            found[code] = report.book_value
        elif share and shares is not None and (company := companies.get(share.group(1))):
            found[code] = company.book_value * shares
    return found


def price_notices(
    items: Sequence[watchlist.WatchItem], quotes: Mapping[str, Quote], prices: Prices, now: datetime
) -> list[Notice]:
    fresh = {
        item.ticker: quote
        for item in items
        if (quote := quotes.get(item.ticker)) is not None
        and quote.price.currency is item.currency
        and quote.as_of >= now - _STALE_QUOTE
    }
    asked = [
        item.ticker
        for item in items
        if item.max_price_to_book is not None
        and item.currency is Currency.BRL
        and item.ticker in fresh
    ]
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        books = _book_values(asked, prices)
        found: list[Notice] = []
        for item in items:
            if (quote := fresh.get(item.ticker)) is None:
                continue
            price, book = quote.price.amount, books.get(item.ticker)
            reached = []
            if item.ceiling is not None and price <= item.ceiling.amount:
                reached.append("preço teto")
            if (
                item.max_price_to_book is not None
                and book is not None
                and book > 0
                and (price / book).quantize(_CENT, ROUND_HALF_UP) <= item.max_price_to_book
            ):
                reached.append("P/VP")
            if reached:
                found.append(
                    Notice(
                        f"price:{item.ticker}:{now:%Y-%m}",
                        f"{item.ticker} chegou ao {' e ao '.join(reached)} que você definiu",
                        "/analise/oportunidades",
                    )
                )
    return found


def alert_notices(
    rows: Sequence[PriceAlertRow], quotes: Mapping[str, Quote], now: datetime
) -> list[Notice]:
    """Alertas que o preço de agora alcança: uma vez cada. O texto não leva o valor."""
    return [
        Notice(
            f"alert:{row.id}",
            f"{'Dólar' if row.ticker == DOLLAR else row.ticker} chegou ao preço do seu alerta",
            "/analise/grafico",
        )
        for row in rows
        if (quote := quotes.get(row.ticker)) is not None
        and quote.price.currency.value == row.currency
        and quote.as_of >= now - _STALE_QUOTE
        and reached(row.direction, row.price, quote.price.amount)
    ]


def deliver(
    factory: sessionmaker[Session],
    sender: Sender,
    user_id: uuid.UUID,
    notices: Sequence[Notice],
    now: datetime,
    *,
    only: str | None = None,
) -> int:
    """Grava os avisos novos e chama os aparelhos (só `only`, se vier). Grava antes: o aparelho
    pergunta o texto assim que recebe. Se nenhum recebeu, esquece, e amanhã tenta de novo."""
    with transaction(factory) as session:
        phones = PhoneRepository(session)
        sent = phones.sent_keys(user_id)
        fresh = [n for n in notices if n.key == TEST_KEY or n.key not in sent]
        if not fresh:
            return 0
        for notice in fresh:
            phones.record(user_id, notice.key, notice.title, notice.url, now, notice.detail)
        devices = [
            (row.id, row.endpoint)
            for row in phones.list_for(user_id)
            if only is None or row.endpoint == only
        ]
    results = [(device_id, sender.send(endpoint)) for device_id, endpoint in devices]
    received = sum(result is Delivery.SENT for _, result in results)
    with transaction(factory) as session:
        phones = PhoneRepository(session)
        for device_id, result in results:
            if result is Delivery.GONE:
                phones.remove(user_id, device_id)
        if received == 0:
            phones.forget(user_id, [n.key for n in fresh])
    return received


def tell(
    factory: sessionmaker[Session],
    sender: Sender,
    user_id: uuid.UUID,
    notice: Notice,
    now: datetime,
) -> None:
    """Um aviso na hora, fora da conferência do dia. Nunca lança: quem chama já respondeu."""
    try:
        with transaction(factory) as session:
            if not PhoneRepository(session).list_for(user_id):
                return
        deliver(factory, sender, user_id, [notice], now.astimezone(UTC))
    except Exception as exc:
        logger.warning("phone notice failed error=%s", type(exc).__name__)


def _check(  # noqa: PLR0917 - os mesmos da rodada, mais a pessoa
    factory: sessionmaker[Session],
    sender: Sender,
    prices: Prices,
    keys: Keys,
    user_id: uuid.UUID,
    now: datetime,
    general: Sequence[Notice],
    banks: BankSource | None,
) -> int:
    with transaction(factory) as session:
        notices = [*due_notices(session, keys, user_id, now.date(), banks), *general]
        wanted = any(row.prices for row in PhoneRepository(session).list_for(user_id))
        items = watchlist.list_items(WatchlistRepository(session), user_id) if wanted else []
        alerts = list(PriceAlertRepository(session).list_for(user_id)) if wanted else []
        user = UserRepository(session).get(user_id)
        below = None if user is None else user.dollar_below
        portfolios = [row.id for row in PortfolioRepository(session).list_rows(user_id)]
    if below is not None and prices.dollar is not None:
        rates = prices.dollar.usd_sell(now.date() - _STALE_QUOTE, now.date())
        if found := dollar_notice(below, rates, now.date()):
            notices.append(found)
    limited = [i for i in items if i.ceiling is not None or i.max_price_to_book is not None]
    if limited or alerts:  # fora da transação: a rede não segura uma conexão do banco
        quotes = prices.quotes.get_quotes(
            {a.ticker: Currency(a.currency) for a in alerts}
            | {i.ticker: i.currency for i in limited}
        )
        notices += alert_notices(alerts, quotes, now)
        notices += price_notices(limited, quotes, prices, now)
    if wanted and prices.events is not None:
        try:
            pending, offers = waiting(factory, user_id, portfolios, prices.events, today=now.date())
            notices += event_notices(pending, offers, now.date())
        except Exception as exc:  # fonte pública fora do ar não cala os outros avisos
            logger.warning("event notices failed error=%s", type(exc).__name__)
    return deliver(factory, sender, user_id, notices, now.astimezone(UTC))


def run(
    factory: sessionmaker[Session],
    sender: Sender,
    prices: Prices,
    keys: Keys,
    now: datetime,
    *,
    backup: Notice | None = None,
    banks: BankSource | None = None,
) -> int:
    """A conferência do dia, das 9h em diante (`now` no fuso do app). Devolve quantos
    aparelhos receberam. O erro de uma pessoa não cala os avisos das outras."""
    if now.time() < START:
        return 0
    with transaction(factory) as session:
        phones = PhoneRepository(session)
        people = phones.claim(now.date())
        if people:
            phones.forget_before(now - _KEEP)
    general = [notice for notice in (month_notice(now.date()), backup) if notice]
    received = 0
    for user_id in people:
        try:
            received += _check(factory, sender, prices, keys, user_id, now, general, banks)
        except Exception as exc:
            logger.warning("phone notices failed error=%s", type(exc).__name__)
    if people:
        logger.info("phone notices checked people=%d received=%d", len(people), received)
    return received
