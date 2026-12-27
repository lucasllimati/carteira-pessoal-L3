"""Proventos automáticos: do anúncio público (B3) ao provento estimado da pessoa.

- **Ativo pelo ISIN:** o anúncio vem por ISIN; a classe sai do código (`ACNOR` ON → 3,
  `ACNPR` PN → 4, `ACNPA` → 5, `ACNPB` → 6, `ACNPC` → 7, `ACNPD` → 8; units `CDA` e
  cotas de FII `CTF` → 11). Recibos, direitos e outros papéis ficam fora.
- **Valor:** bruto = quantidade na data com vezes o valor por ação. No JCP, o IRRF é
  tributado no pagamento ou crédito (Perguntão 2026, pergunta 320), regra
  `JCP_WITHHOLDING` (Lei 9.249/1995, art. 9º, § 2º; 17,5% desde 2026 pela LC
  224/2025). A aprovação do anúncio nem sempre é o crédito, então a estimativa usa a
  **maior** alíquota entre a da aprovação e a do pagamento (dúvida 20, decidida pelo
  dono em 28/11/2026): aprovado em 2025 e pago em 2026 estima 17,5%. Dividendos e
  rendimentos de FII: sem retenção (a Lei 15.270/2025 segue sem cálculo, dúvida 2 de
  `docs/fiscal/duvidas.md`).
- Arredondamento a centavos (HALF_EVEN): o bruto (o crédito sai em centavos) e o IRRF
  sobre esse bruto já arredondado (caso `jcp-001`); o líquido é a diferença. É uma
  **estimativa**: o informe da corretora e o arquivo da B3 trazem o valor real.
- **Real e anúncio** (`without_real`): no mesmo ativo, tipo e pagamento, cada provento
  real cobre o anúncio de valor estimado mais próximo; os que sobram seguem estimados.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_EVEN, Decimal, localcontext
from typing import Protocol

from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.money import DOMAIN_DECIMAL_CONTEXT, Currency, Money
from carteira.domain.portfolio.event_prices import SubscriptionOffer
from carteira.domain.portfolio.event_search import PublicEvent
from carteira.domain.tax.rules import JCP_WITHHOLDING, in_force

_CENT = Decimal("0.01")
_ZERO = Decimal(0)
_ISIN = re.compile(
    r"BR([A-Z][A-Z0-9]{3})(ACN(OR|PR|PA|PB|PC|PD)|CDA[A-Z0-9]{2}|CTF[A-Z0-9]{2})[0-9]"
)
_SHARE_CLASS = {"OR": "3", "PR": "4", "PA": "5", "PB": "6", "PC": "7", "PD": "8"}


@dataclass(frozen=True, slots=True)
class Announcement:
    """Provento anunciado: valor **bruto** por ação ou cota, na moeda da B3 (reais)."""

    ticker: str
    kind: IncomeKind
    rate: Decimal
    com_date: date
    pay_date: date
    approved_on: date | None
    source_ref: str  # ISIN|data com|pagamento|tipo: identifica o anúncio


@dataclass(frozen=True, slots=True)
class AnnouncementFetch:
    announcements: list[Announcement] = field(default_factory=list)
    # Códigos que não vieram (falha, resposta estranha, limite): o app avisa e segue.
    failed: list[str] = field(default_factory=list)
    # Anúncios fora do escopo: amortização, recibos e direitos, sem data de pagamento.
    ignored: int = 0
    # Desdobros, grupamentos e bonificações da mesma resposta (ADR 0031).
    events: list[PublicEvent] = field(default_factory=list)
    # Ofertas de subscrição da mesma resposta (ADR 0048).
    offers: list[SubscriptionOffer] = field(default_factory=list)
    # Códigos cujos eventos vieram estranhos: os proventos deles continuam valendo.
    events_failed: list[str] = field(default_factory=list)


class AnnouncementProvider(Protocol):
    def announcements(
        self, *, companies: Iterable[str], funds: Iterable[str]
    ) -> AnnouncementFetch: ...


@dataclass(frozen=True, slots=True)
class AutoIncome:
    event: IncomeEvent  # valor líquido estimado, com a data com e a quantidade
    gross: Money
    withheld: Money


def ticker_from_isin(isin: str) -> str | None:
    found = _ISIN.fullmatch(isin)
    if found is None:
        return None
    company, kind, share_class = found.group(1), found.group(2), found.group(3)
    if kind.startswith("ACN"):
        return company + _SHARE_CLASS[share_class]
    return company + "11"


def _cents(value: Decimal) -> Decimal:
    return value.quantize(_CENT, rounding=ROUND_HALF_EVEN)


def withholding_rate(announcement: Announcement) -> Decimal:
    """IRRF do provento: só o JCP retém. Conservador na virada de alíquota: a maior entre
    a vigente na aprovação (quando há) e a vigente no pagamento (dúvida 20)."""
    if announcement.kind is not IncomeKind.JCP:
        return Decimal(0)
    days = [announcement.pay_date]
    if announcement.approved_on is not None:
        days.append(announcement.approved_on)
    return max(in_force(JCP_WITHHOLDING, day) for day in days)


def estimate(announcement: Announcement, quantity: Decimal) -> AutoIncome | None:
    """Provento estimado de quem tinha `quantity` no fechamento da data com; `None` sem
    posição ou quando o valor não chega a um centavo."""
    if quantity <= 0:
        return None
    with localcontext(DOMAIN_DECIMAL_CONTEXT):
        gross = _cents(quantity * announcement.rate)
        withheld = _cents(gross * withholding_rate(announcement))
    net = gross - withheld
    if net <= 0:
        return None
    event = IncomeEvent(
        pay_date=announcement.pay_date,
        ticker=announcement.ticker,
        kind=announcement.kind,
        amount=Money(net, Currency.BRL),
        ex_date=announcement.com_date,
        quantity=quantity,
    )
    return AutoIncome(event, Money(gross, Currency.BRL), Money(withheld, Currency.BRL))


def without_real(estimates: Sequence[Decimal | None], real: Sequence[Decimal]) -> list[int]:
    """Índices dos anúncios de um mesmo ativo, tipo e pagamento que ainda não têm o real.

    Cada real (do maior para o menor) cobre o anúncio de valor estimado mais próximo;
    anúncio sem estimativa (sem posição) conta como zero. Dois JCPs pagos no mesmo dia e
    só um no arquivo: o outro continua estimado.
    """
    remaining = list(range(len(estimates)))
    for amount in sorted(real, reverse=True):
        if not remaining:
            break
        closest = min(remaining, key=lambda i: (abs((estimates[i] or _ZERO) - amount), i))
        remaining.remove(closest)
    return remaining


def jcp_approvals(announcements: Iterable[Announcement]) -> list[tuple[str, date, date]]:
    """(ativo, pagamento, aprovação) de cada JCP aprovado antes de pagar, um por pagamento
    (dúvida 18, caso jcp-002). Dois JCPs no mesmo pagamento: a aprovação mais antiga se as
    duas caem no mesmo ano; em anos diferentes não dá para saber qual é qual, e o
    pagamento vale (nada é guardado)."""
    found: dict[tuple[str, date], set[date]] = {}
    for item in announcements:
        if item.kind is IncomeKind.JCP and item.approved_on and item.approved_on <= item.pay_date:
            found.setdefault((item.ticker, item.pay_date), set()).add(item.approved_on)
    return [
        (ticker, pay, min(days))
        for (ticker, pay), days in sorted(found.items())
        if len({day.year for day in days}) == 1
    ]


@dataclass(frozen=True, slots=True)
class RealIncome[K]:
    """Provento real (do extrato ou manual) ainda sem a data com."""

    key: K
    ticker: str
    kind: IncomeKind
    pay_date: date


def record_dates[K](
    real: Iterable[RealIncome[K]], announcements: Iterable[Announcement]
) -> list[tuple[K, date]]:
    """A data com de cada provento real, tirada do anúncio do mesmo ativo e pagamento.

    O extrato da B3 só traz o pagamento; sem a data com, a conferência de quantidade olha
    uma janela e erra quando houve compra entre a data com e o pagamento. Vale o anúncio
    do mesmo tipo; sem ele, qualquer anúncio do pagamento (o extrato chama de "Rendimento"
    o que a B3 anuncia como dividendo). Só quando sobra uma única data com, até o
    pagamento: duas datas para o mesmo pagamento ficam como estão (sem palpite).
    """
    by_payment: dict[tuple[str, date], list[Announcement]] = {}
    for item in announcements:
        by_payment.setdefault((item.ticker, item.pay_date), []).append(item)
    found: list[tuple[K, date]] = []
    for row in real:
        candidates = by_payment.get((row.ticker, row.pay_date), [])
        same_kind = [item for item in candidates if item.kind is row.kind]
        days = {item.com_date for item in same_kind or candidates}
        if len(days) == 1:
            (day,) = days
            if day <= row.pay_date:
                found.append((row.key, day))
    return found
