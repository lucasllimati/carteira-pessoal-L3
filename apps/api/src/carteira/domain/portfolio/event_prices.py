"""Preço por ação dos eventos: o que as fontes oficiais dizem e a quem isso serve (ADR 0048).

- **Subscrição:** a B3 publica preço, proporção e prazo de cada oferta recente. O evento da
  carteira é a conversão do recibo, dias ou meses depois do prazo: vale a oferta encerrada até
  `CONVERSION` antes dele, e só se for uma. Com duas, não dá para saber qual, e nada é sugerido.
- **Bonificação:** a B3 não publica o valor. O formulário de referência da CVM o traz para as
  de 2017 a 2022; depois disso, o app só aponta o comunicado oficial da empresa.
- Tudo aqui é sugestão: a pessoa confirma antes de gravar, porque o valor entra no preço médio.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from fractions import Fraction
from math import floor
from typing import Protocol

from carteira.domain.ledger import CorporateEvent, CorporateEventKind, LedgerEntry
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT
from carteira.domain.portfolio.position import quantities_at

CONVERSION = timedelta(days=150)
_APPROVED_BEFORE = timedelta(days=75)  # a aprovação sai antes da data-ex e do crédito
_APPROVED_AFTER = timedelta(days=7)
_SAME_PERCENTAGE = Decimal("0.05")
_WHOLE = 100
_CENT = Decimal("0.01")


@dataclass(frozen=True, slots=True)
class SubscriptionOffer:
    ticker: str
    com_date: date  # quem tinha o ativo no fim deste dia recebe o direito
    price: Decimal
    percentage: Decimal  # direitos para cada 100 ações ou cotas
    last_day: date  # fim do prazo na B3; a corretora pode fechar antes


@dataclass(frozen=True, slots=True)
class BonusPrice:
    day: date
    percentage: Decimal
    price: Decimal


@dataclass(frozen=True, slots=True)
class Filing:
    """Comunicado da empresa na CVM."""

    day: date
    title: str
    url: str


@dataclass(frozen=True, slots=True)
class CompanyBonuses:
    prices: tuple[BonusPrice, ...] = ()
    filings: tuple[Filing, ...] = ()


class BonusProvider(Protocol):
    def bonuses(self) -> Mapping[str, CompanyBonuses]:
        """Por código de 4 letras; vazio quando a CVM não respondeu."""
        ...


@dataclass(frozen=True, slots=True)
class PriceHint:
    """O preço oficial, ou só o comunicado onde a pessoa o encontra."""

    price: Decimal | None = None
    url: str | None = None


@dataclass(frozen=True, slots=True)
class OpenOffer:
    offer: SubscriptionOffer
    held: Decimal
    rights: Decimal  # quantas dá para subscrever, sem a fração

    @property
    def total(self) -> Decimal:
        with localcontext(DOMAIN_DECIMAL_CONTEXT):
            return (self.rights * self.offer.price).quantize(_CENT, ROUND_HALF_EVEN)


def subscription_hint(
    ticker: str, event_date: date, offers: Iterable[SubscriptionOffer]
) -> PriceHint | None:
    near = [
        offer
        for offer in offers
        if offer.ticker == ticker and offer.last_day <= event_date <= offer.last_day + CONVERSION
    ]
    return PriceHint(near[0].price) if len(near) == 1 else None


def bonus_hint(
    day: date, found: CompanyBonuses | None, percentage: Decimal | None = None
) -> PriceHint | None:
    """`percentage`, quando a fonte do evento a diz, tem de bater com a da CVM."""
    if found is None:
        return None
    start, end = day - _APPROVED_BEFORE, day + _APPROVED_AFTER
    prices = {
        item.price
        for item in found.prices
        if start <= item.day <= end
        and (percentage is None or abs(item.percentage - percentage) <= _SAME_PERCENTAGE)
    }
    filings = [item for item in found.filings if start <= item.day <= end]
    # O primeiro comunicado traz o valor; os seguintes costumam falar do leilão das frações.
    url = min(filings, key=lambda item: item.day).url if filings else None
    price = prices.pop() if len(prices) == 1 else None
    return None if price is None and url is None else PriceHint(price, url)


def percentage_of(ratio: Fraction) -> Decimal:
    """A bonificação de fator 1,1 dá 10 ações para cada 100."""
    extra = (ratio - 1) * _WHOLE
    return Decimal(extra.numerator) / Decimal(extra.denominator)


def needs_price(event: CorporateEvent) -> bool:
    return event.cost_pending and event.kind in {
        CorporateEventKind.BONUS,
        CorporateEventKind.SUBSCRIPTION,
    }


def open_offers(
    offers: Iterable[SubscriptionOffer],
    entries: Mapping[str, Sequence[LedgerEntry]],
    *,
    today: date,
) -> list[OpenOffer]:
    """As ofertas com prazo aberto que dão ao menos um direito a quem tem o ativo. Antes de a
    data com chegar, a conta usa a posição de hoje."""
    found: list[OpenOffer] = []
    for offer in sorted(offers, key=lambda item: (item.last_day, item.ticker)):
        if offer.last_day < today or offer.ticker not in entries:
            continue
        key = (offer.ticker, min(offer.com_date, today))
        held = quantities_at(entries[offer.ticker], [key]).get(key, Decimal(0))
        rights = Decimal(floor(Fraction(held) * Fraction(offer.percentage) / _WHOLE))
        if rights > 0:
            found.append(OpenOffer(offer, held, rights))
    return found
