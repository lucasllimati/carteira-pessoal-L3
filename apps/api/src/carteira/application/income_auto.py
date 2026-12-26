"""Proventos automáticos: concilia os anúncios públicos da B3 com o estimado (ADR 0011).

Em duas fases, para a conexão com o banco não ficar presa durante a chamada à B3:
`wanted_codes` lê o que perguntar (transação curta), a rota busca na B3 sem conexão e
`sync_income` grava numa transação nova, sob a trava da pessoa (`lock_user`), relendo o
ledger e os proventos. Assim uma importação ao mesmo tempo não deixa real e estimado
juntos.

- Ativos: os da carteira em uso negociados em reais. Ações (classe `acoes`, inclusive
  units) vão pela rota de empresas; FIIs (`fiis`), pela de fundos. ETF, BDR e o resto
  ficam fora (sem anúncio de provento na B3 ou com outra tributação). Saem os códigos de
  4 letras de tudo o que a pessoa tem ou já teve na carteira.
- Quantidade: a posição no fim da data com, recalculada do ledger. Sem posição, nada.
  Data com ainda por vir: não estima (a quantidade não é conhecida), só conta.
- Real e estimado (`domain.income_auto.without_real`): no mesmo ativo, tipo e
  pagamento, cada real cobre um anúncio; o que sobra é estimado.
- Conciliação: cada busca deixa os estimados iguais ao que os anúncios e o ledger dizem
  hoje. Cria o novo, atualiza o valor quando a posição mudou, apaga o que perdeu o
  sentido (anúncio remarcado ou corrigido, real que chegou, posição que sumiu). Só apaga
  dentro da janela que a B3 devolveu para aquele código (da data com mais antiga da
  resposta em diante): o que ela não mostra mais fica como está.
- Anúncio com a data com por vir fica em `income_announcements` (trocado a cada busca):
  a agenda e a projeção o mostram como "anunciado", pela quantidade de hoje. Depois da
  data com, a busca o troca pelo estimado com a mesma `dedupe_key`, sem duplicar.
- Data com dos reais: o provento do extrato (ou manual) sem data com ganha a do anúncio
  do mesmo ativo e pagamento (`domain.income_auto.record_dates`), se for uma só. A que a
  pessoa informou nunca é trocada.
- Estimado que a pessoa excluiu não volta (`dismissed_keys`), nem depois de uma troca de
  código (a chave do código antigo também vale).
"""

import hashlib
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.models import IncomeAnnouncementRow, IncomeEventRow
from carteira.adapters.persistence.repositories import (
    AssetRepository,
    IncomeRepository,
    LedgerRepository,
)
from carteira.application.allocation import resolve_classes
from carteira.application.dedupe import yahoo_key
from carteira.application.limits import MAX_INCOME_PER_USER, require_room
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.income_auto import (
    Announcement,
    AnnouncementFetch,
    AutoIncome,
    estimate,
    jcp_approvals,
    record_dates,
    without_real,
)
from carteira.domain.income_estimates import Estimate, covered, nearby, same_event
from carteira.domain.ledger import CorporateEvent, LedgerEntry, Trade
from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.position import positions_at
from carteira.domain.ticker_alias import equivalents

_CODE_LENGTH = 4
_ZERO = Decimal(0)
MAX_ANNOUNCEMENTS = 500  # por carteira; os de pagamento mais próximo ficam
_IN_SCOPE = (AssetClass.ACOES, AssetClass.FIIS)


@dataclass(frozen=True, slots=True)
class SyncResult:
    created: int = 0
    updated: int = 0  # estimado com outro valor (a posição na data com mudou)
    removed: int = 0  # estimado que perdeu o sentido (anúncio mudou, real chegou, sem posição)
    already: int = 0  # já havia o real ou o mesmo estimado
    without_position: int = 0  # anúncio de ativo que a pessoa não tinha na data com
    upcoming: int = 0  # anúncio com a data com ainda por vir
    ignored: int = 0  # anúncios fora do escopo (amortização, recibos, sem pagamento)
    dated: int = 0  # proventos do extrato que ganharam a data com do anúncio
    failed: list[str] = field(default_factory=list)  # códigos que a B3 não devolveu

    @property
    def changed(self) -> bool:
        return bool(self.created or self.updated or self.removed or self.dated)


@dataclass(frozen=True, slots=True)
class Wanted:
    companies: frozenset[str]
    funds: frozenset[str]


@dataclass(frozen=True, slots=True)
class Sources:
    ledger: LedgerRepository
    income: IncomeRepository
    assets: AssetRepository


def _auto_key(announcement: Announcement) -> str:
    raw = f"auto|{announcement.ticker}|{announcement.source_ref}"
    return hashlib.sha256(raw.encode()).hexdigest()


def _was_dismissed(
    announcement: Announcement, aliases: Mapping[str, str], dismissed: set[str]
) -> bool:
    """A pessoa excluiu este estimado, com o código de hoje ou com um código antigo do
    mesmo papel (a chave leva o código; troca de código, ADR 0013). Vale também quando o
    excluído era o do Yahoo para a mesma data com (ADR 0025)."""
    return any(
        _auto_key(replace(announcement, ticker=code)) in dismissed
        or any(yahoo_key(code, day) in dismissed for day in nearby(announcement.com_date))
        for code in equivalents(aliases, announcement.ticker)
    )


def _in_scope(
    sources: Sources, user_id: uuid.UUID, entries: Sequence[LedgerEntry]
) -> dict[str, tuple[AssetClass, date]]:
    """Ações e FIIs em reais da carteira: classe e a data do primeiro lançamento."""
    first: dict[str, date] = {}
    for entry in entries:
        if (isinstance(entry, Trade) and entry.unit_price.currency is Currency.BRL) or (
            isinstance(entry, CorporateEvent) and entry.currency is Currency.BRL
        ):
            day = entry.trade_date if isinstance(entry, Trade) else entry.event_date
            first[entry.ticker] = min(day, first.get(entry.ticker, day))
    classes = resolve_classes(
        ((ticker, Currency.BRL) for ticker in sorted(first)), sources.assets.classes(user_id)
    )
    return {t: (classes[t], day) for t, day in first.items() if classes[t] in _IN_SCOPE}


def wanted_codes(sources: Sources, user_id: uuid.UUID) -> Wanted:
    """Fase 1: os códigos de 4 letras a perguntar à B3."""
    scope = _in_scope(sources, user_id, sources.ledger.list_ledger(user_id))
    return Wanted(
        companies=frozenset(
            t[:_CODE_LENGTH] for t, (c, _) in scope.items() if c is AssetClass.ACOES
        ),
        funds=frozenset(t[:_CODE_LENGTH] for t, (c, _) in scope.items() if c is AssetClass.FIIS),
    )


@dataclass(slots=True)
class _Plan:
    desired: dict[str, AutoIncome] = field(default_factory=dict)
    already: int = 0
    without_position: int = 0
    upcoming: int = 0
    announced: dict[str, Announcement] = field(default_factory=dict)  # data com por vir


class _RealOnAnotherDay:
    """Reais do mesmo ativo e tipo lançados com outro dia de pagamento (quem lança à mão
    nem sempre põe o dia exato): até `SAME_EVENT_DAYS` de diferença na data com ou no
    pagamento é o mesmo provento. Cada real cobre um anúncio só."""

    def __init__(
        self, real: Sequence[IncomeEvent], exact: set[tuple[str, IncomeKind, date]]
    ) -> None:
        self._free: dict[tuple[str, IncomeKind], list[IncomeEvent]] = {}
        for event in real:
            if (event.ticker, event.kind, event.pay_date) not in exact:
                self._free.setdefault((event.ticker, event.kind), []).append(event)

    def covers(self, estimated: AutoIncome | None) -> bool:
        if estimated is None:
            return False
        announced = estimated.event
        # O reembolso de ação alugada pode vir sem o tipo ("outro"): vale para qualquer um.
        return self._take(announced, announced.kind) or self._take(announced, IncomeKind.OTHER)

    def _take(self, announced: IncomeEvent, kind: IncomeKind) -> bool:
        free = self._free.get((announced.ticker, kind), [])
        for index, event in enumerate(free):
            if kind is not announced.kind and not event.reimbursement:
                continue
            if same_event(event.pay_date, announced.pay_date) or (
                event.ex_date is not None
                and announced.ex_date is not None
                and same_event(event.ex_date, announced.ex_date)
            ):
                del free[index]
                return True
        return False


def _desired(
    sources: Sources,
    user_id: uuid.UUID,
    entries: Sequence[LedgerEntry],
    *,
    scope: dict[str, tuple[AssetClass, date]],
    announcements: Sequence[Announcement],
    today: date,
) -> _Plan:
    """O estimado que cada anúncio pede hoje (chave → valor), sem o que já tem o real."""
    plan = _Plan()
    relevant: list[Announcement] = []
    for item in announcements:
        if item.ticker not in scope:
            continue
        if item.com_date > today:
            plan.upcoming += 1
            plan.announced[_auto_key(item)] = item
        elif item.com_date < scope[item.ticker][1]:
            plan.without_position += 1  # antes do primeiro lançamento do ativo
        else:
            relevant.append(item)
    days = sorted({item.com_date for item in relevant})
    pictures = dict(zip(days, positions_at(entries, days), strict=True))
    groups: dict[tuple[str, IncomeKind, date], list[Announcement]] = {}
    for item in relevant:
        groups.setdefault((item.ticker, item.kind, item.pay_date), []).append(item)
    real = sources.income.real_amounts(user_id)
    other_day = _RealOnAnotherDay(sources.income.real_events(user_id), set(groups))
    dismissed = sources.income.dismissed_keys(user_id)
    aliases = sources.ledger.ticker_aliases(user_id)
    for group_key, group in groups.items():
        found = []
        for item in group:
            position = pictures[item.com_date].get(item.ticker)
            found.append(estimate(item, position.quantity if position else _ZERO))
        amounts = [result.event.amount.amount if result else None for result in found]
        missing = [
            index
            for index in without_real(amounts, real.get(group_key, []))
            if not other_day.covers(found[index])
        ]
        plan.already += len(group) - len(missing)
        for index in missing:
            key, result = _auto_key(group[index]), found[index]
            if _was_dismissed(group[index], aliases, dismissed):
                continue
            if result is None:
                plan.without_position += 1
            else:
                plan.desired[key] = result
    return plan


def _same(row: IncomeEventRow, wanted: AutoIncome) -> bool:
    return (row.amount, row.gross_amount, row.quantity) == (
        wanted.event.amount.amount,
        wanted.gross.amount,
        wanted.event.quantity,
    )


def sync_income(
    sources: Sources, user_id: uuid.UUID, fetched: AnnouncementFetch, *, today: date
) -> SyncResult:
    """Fase 3: concilia os estimados da carteira com os anúncios, sob a trava da pessoa."""
    sources.ledger.lock_user(user_id)
    entries = sources.ledger.list_ledger(user_id)
    scope = _in_scope(sources, user_id, entries)
    plan = _desired(
        sources, user_id, entries, scope=scope, announcements=fetched.announcements, today=today
    )
    window: dict[str, date] = {}
    for item in fetched.announcements:
        code = item.ticker[:_CODE_LENGTH]
        window[code] = min(item.com_date, window.get(code, item.com_date))
    auto = sources.income.list_auto(user_id)
    # O anúncio da B3 é mais exato que o histórico do Yahoo (ADR 0025): toma o lugar dele.
    stale: list[uuid.UUID] = sorted(
        covered(
            [
                Estimate(row.id, row.ticker, row.ex_date)
                for row in auto
                if row.per_share is not None and row.ex_date is not None
            ],
            [item.event for item in plan.desired.values()],
        )
    )
    changes = []
    already = plan.already
    for row in auto:
        if row.per_share is not None:
            continue  # do Yahoo: só sai quando um anúncio o cobre
        wanted = plan.desired.pop(row.dedupe_key, None)
        if wanted is not None:
            if _same(row, wanted):
                already += 1
            else:
                changes.append((row.id, wanted.event, wanted.gross.amount))
            continue
        start = window.get(row.ticker[:_CODE_LENGTH])
        reviewed = start is not None and row.ex_date is not None and row.ex_date >= start
        if row.ticker not in scope or reviewed:
            stale.append(row.id)
    removed = sources.income.delete_ids(user_id, stale)
    sources.income.update_auto(user_id, changes)
    fresh = [(r.event, r.gross.amount, key) for key, r in plan.desired.items()]
    require_room(sources.income.count(user_id), len(fresh), MAX_INCOME_PER_USER)
    created = sources.income.add_auto(user_id, fresh)
    # Dúvida 18: a aprovação de cada JCP fica guardada para o IRPF (ano do crédito).
    # Só dos ativos da carteira (o teto natural da tabela), um por pagamento. JCP anunciado
    # sem aprovação válida apaga a data guardada antes (a B3 corrigiu o anúncio).
    mine = [a for a in fetched.announcements if a.ticker in scope]
    kept = jcp_approvals(mine)
    taken = {(ticker, pay) for ticker, pay, _ in kept}
    cleared = sorted({(a.ticker, a.pay_date) for a in mine if a.kind is IncomeKind.JCP} - taken)
    sources.income.save_jcp_approvals(user_id, kept, clear=cleared)
    # O extrato só traz o pagamento: a data com do anúncio deixa a conferência de
    # quantidade exata (compra entre a data com e o pagamento não vira aviso).
    dated = sources.income.save_record_dates(
        user_id, record_dates(sources.income.without_record_date(user_id), mine)
    )
    announced = sorted(plan.announced.items(), key=lambda pair: (pair[1].pay_date, pair[0]))
    sources.income.replace_announcements(
        user_id, fetched.failed, announced, limit=MAX_ANNOUNCEMENTS
    )
    return SyncResult(
        created=created,
        updated=len(changes),
        removed=removed,
        already=already,
        without_position=plan.without_position,
        upcoming=plan.upcoming,
        ignored=fetched.ignored,
        dated=dated,
        failed=sorted(fetched.failed),
    )


@dataclass(frozen=True, slots=True)
class Announced:
    """Linha da agenda. Antes da data com passar, o líquido estimado pela quantidade de
    hoje (`event`, que entra na projeção como "anunciado"); depois, sem valor: quem estima
    é a próxima busca, pela posição na data com."""

    announcement: Announcement
    quantity: Decimal | None = None
    amount: Decimal | None = None
    event: IncomeEvent | None = None


def _from_row(row: IncomeAnnouncementRow) -> Announcement:
    return Announcement(
        row.ticker,
        IncomeKind(row.kind),
        row.rate,
        row.com_date,
        row.pay_date,
        row.approved_on,
        row.dedupe_key,
    )


def list_announced(
    income: IncomeRepository,
    user_id: uuid.UUID,
    quantities: Mapping[str, Decimal],
    *,
    today: date,
) -> list[Announced]:
    """Anúncios guardados que ainda não foram pagos, dos ativos que a pessoa ainda tem.

    Sem duplicar o provento: sai o anúncio cuja chave já virou provento (o estimado da
    busca depois da data com tem a mesma `dedupe_key`) ou foi excluída pela pessoa, e o
    que já tem o real lançado no mesmo ativo, tipo e pagamento (`without_real`)."""
    items = [_from_row(row) for row in income.list_announcements(user_id) if row.pay_date >= today]
    taken = income.existing_keys(user_id, [item.source_ref for item in items])
    taken |= income.dismissed_keys(user_id)
    items = [item for item in items if item.source_ref not in taken]
    found: list[Announced] = []
    for item in items:
        if item.com_date < today:
            found.append(Announced(item))
            continue
        quantity = quantities.get(item.ticker, _ZERO)
        result = estimate(item, quantity)
        if result is not None:
            found.append(Announced(item, quantity, result.event.amount.amount, result.event))
    groups: dict[tuple[str, IncomeKind, date], list[int]] = {}
    for index, entry in enumerate(found):
        a = entry.announcement
        groups.setdefault((a.ticker, a.kind, a.pay_date), []).append(index)
    real = income.real_amounts(user_id)
    kept: set[int] = set()
    for group_key, indexes in groups.items():
        amounts = [found[i].amount for i in indexes]
        kept.update(indexes[i] for i in without_real(amounts, real.get(group_key, [])))
    return [entry for index, entry in enumerate(found) if index in kept]
