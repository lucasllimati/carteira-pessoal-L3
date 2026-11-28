"""Proventos automáticos: busca os anúncios públicos da B3 e grava o estimado (ADR 0011).

- Ativos: os da carteira em uso negociados em reais. Ações (classe `acoes`, inclusive
  units) vão pela rota de empresas; FIIs (`fiis`), pela de fundos. ETF, BDR e o resto
  ficam fora (sem anúncio de provento na B3 ou com outra tributação).
- Sai só o código de 4 letras de cada empresa ou fundo.
- Quantidade: a posição no fim da data com, recalculada do ledger. Sem posição, nada.
- Sem duplicar: anúncio que já tem o real (manual ou do arquivo, mesmo ativo, tipo e
  pagamento) é pulado; a chave do anúncio torna a busca idempotente.
- Valor estimado (bruto, IRRF do JCP, líquido) em `domain/income_auto.estimate`.
"""

import hashlib
import uuid
from dataclasses import dataclass, field
from decimal import Decimal

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    IncomeRepository,
    LedgerRepository,
)
from carteira.application.allocation import resolve_classes
from carteira.application.limits import MAX_INCOME_PER_USER, require_room
from carteira.domain.income_auto import AnnouncementProvider, estimate
from carteira.domain.ledger import CorporateEvent, Trade
from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.position import positions_at

_CODE_LENGTH = 4
_ZERO = Decimal(0)


@dataclass(frozen=True, slots=True)
class SyncResult:
    created: int = 0
    already: int = 0  # já havia o real ou o mesmo estimado
    without_position: int = 0  # anúncio de ativo que a pessoa não tinha na data com
    ignored: int = 0  # anúncios fora do escopo (amortização, recibos, sem pagamento)
    failed: list[str] = field(default_factory=list)  # códigos que a B3 não devolveu


@dataclass(frozen=True, slots=True)
class Sources:
    ledger: LedgerRepository
    income: IncomeRepository
    assets: AssetRepository
    provider: AnnouncementProvider


def _auto_key(source_ref: str, ticker: str) -> str:
    return hashlib.sha256(f"auto|{ticker}|{source_ref}".encode()).hexdigest()


def sync_income(sources: Sources, user_id: uuid.UUID) -> SyncResult:
    entries = sources.ledger.list_ledger(user_id)
    tickers = {
        entry.ticker
        for entry in entries
        if (isinstance(entry, Trade) and entry.unit_price.currency is Currency.BRL)
        or (isinstance(entry, CorporateEvent) and entry.currency is Currency.BRL)
    }
    classes = resolve_classes(
        ((ticker, Currency.BRL) for ticker in sorted(tickers)), sources.assets.classes(user_id)
    )
    companies = {t[:_CODE_LENGTH] for t in tickers if classes[t] is AssetClass.ACOES}
    funds = {t[:_CODE_LENGTH] for t in tickers if classes[t] is AssetClass.FIIS}
    fetched = sources.provider.announcements(companies=companies, funds=funds)
    relevant = [a for a in fetched.announcements if a.ticker in tickers]
    days = sorted({a.com_date for a in relevant})
    pictures = dict(zip(days, positions_at(entries, days), strict=True))
    real = sources.income.natural_keys(user_id)
    items = []
    already = without_position = 0
    for announcement in relevant:
        if (announcement.ticker, announcement.kind, announcement.pay_date) in real:
            already += 1
            continue
        position = pictures[announcement.com_date].get(announcement.ticker)
        result = estimate(announcement, position.quantity if position else _ZERO)
        if result is None:
            without_position += 1
            continue
        key = _auto_key(announcement.source_ref, announcement.ticker)
        items.append((result.event, result.gross.amount, key))
    new_keys = [key for _, _, key in items]
    known = sources.income.existing_keys(user_id, new_keys)
    fresh = [item for item in items if item[2] not in known]
    require_room(sources.income.count(user_id), len(fresh), MAX_INCOME_PER_USER)
    created = sources.income.add_auto(user_id, fresh)
    return SyncResult(
        created=created,
        already=already + len(items) - created,
        without_position=without_position,
        ignored=fetched.ignored,
        failed=sorted(fetched.failed),
    )
