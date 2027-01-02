"""Alertas de preço: avisar quando um ativo subir ou cair até um valor (ADR 0062).

- Vale qualquer código, até `MAX_ALERTS` por pessoa. O mesmo ativo, sentido e preço não repete.
- Chegou = algum fechamento guardado desde o dia em que o alerta foi criado, ou a cotação de
  agora, tocou o preço. Os fechamentos contam porque o preço pode tocar e voltar num dia em que
  a pessoa não abriu o app.
- O dólar (`DOLLAR`) também pode ter alerta, sem estar na carteira.
- Só com o opt-in de cotações; só os códigos vão ao provedor. Não compra nem vende nada.
"""

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from decimal import Decimal
from enum import StrEnum
from zoneinfo import ZoneInfo

from carteira.adapters.persistence.models import PriceAlertRow
from carteira.adapters.persistence.price_alerts import PriceAlertRepository
from carteira.adapters.persistence.repositories import AuditRepository, LedgerRepository
from carteira.application.limits import require_room
from carteira.domain.errors import DomainError, InvalidTransactionError
from carteira.domain.ledger import normalize_ticker
from carteira.domain.market import Quote
from carteira.domain.money import Currency

MAX_ALERTS = 100
DOLLAR = "BRL=X"  # o código do dólar em reais no provedor
_ZONE = ZoneInfo("America/Sao_Paulo")


class Direction(StrEnum):
    UP = "up"  # avisa quando subir até o preço
    DOWN = "down"  # avisa quando cair até o preço


class AlertNotFoundError(DomainError):
    """Alerta que não é desta pessoa."""


@dataclass(frozen=True, slots=True)
class AlertView:
    row: PriceAlertRow
    price_now: Decimal | None
    reached_on: date | None


def reached(direction: str, limit: Decimal, price: Decimal) -> bool:
    return price >= limit if direction == Direction.UP.value else price <= limit


def created_on(created: datetime) -> date:
    return created.astimezone(_ZONE).date()


def see_alerts(
    rows: Sequence[PriceAlertRow],
    quotes: Mapping[str, Quote],
    closes: Mapping[tuple[str, Currency], Mapping[date, Decimal]],
    today: date,
) -> list[AlertView]:
    """Os que chegaram primeiro, do mais novo; depois os outros, por código."""
    found = []
    for row in rows:
        quote = quotes.get(row.ticker)
        now = quote.price.amount if quote and quote.price.currency.value == row.currency else None
        since = created_on(row.created_at)
        series = closes.get((row.ticker, Currency(row.currency)), {})
        hit = next(
            (
                day
                for day in sorted(series)
                if day >= since and reached(row.direction, row.price, series[day])
            ),
            None,
        )
        if hit is None and now is not None and reached(row.direction, row.price, now):
            hit = today
        found.append(AlertView(row, now, hit))
    return sorted(
        found,
        key=lambda v: (v.reached_on is None, -(v.reached_on or date.min).toordinal(), v.row.ticker),
    )


def closes_since(rows: Sequence[PriceAlertRow], today: date) -> list[date]:
    """Os dias a ler: do alerta mais antigo até ontem, no máximo um ano."""
    if not rows:
        return []
    first = max(min(created_on(row.created_at) for row in rows), today - timedelta(days=365))
    return [first + timedelta(days=n) for n in range((today - first).days)]


@dataclass(frozen=True, slots=True)
class Alerts:
    repo: PriceAlertRepository
    ledger: LedgerRepository
    audit: AuditRepository
    user_id: uuid.UUID


def add_alert(
    ctx: Alerts, ticker: str, currency: Currency, direction: Direction, price: Decimal
) -> None:
    code = DOLLAR if (ticker, currency) == (DOLLAR, Currency.BRL) else normalize_ticker(ticker)
    ctx.ledger.lock_user(ctx.user_id)  # o limite não estoura com dois envios ao mesmo tempo
    rows = ctx.repo.list_for(ctx.user_id)
    wanted = (code, currency.value, direction.value, price)
    if any((r.ticker, r.currency, r.direction, r.price) == wanted for r in rows):
        raise InvalidTransactionError("Você já tem este alerta.")
    require_room(len(rows), 1, MAX_ALERTS)
    ctx.repo.add(
        PriceAlertRow(
            user_id=ctx.user_id,
            ticker=code,
            currency=currency.value,
            direction=direction.value,
            price=price,
        )
    )
    ctx.audit.record(ctx.user_id, "price_alert.saved", code)


def delete_alert(ctx: Alerts, alert_id: uuid.UUID) -> None:
    if not ctx.repo.delete(ctx.user_id, alert_id):
        raise AlertNotFoundError("Alerta não encontrado.")
    ctx.audit.record(ctx.user_id, "price_alert.deleted", "alerta de preço")
