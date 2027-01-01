"""Proventos pelo histórico do Yahoo (ADR 0025): grava o que a conferência encontra.

`income_check.py` compara; aqui a pessoa pede para acertar. Como na busca da B3, são duas
transações com o Yahoo no meio: ler, perguntar sem conexão aberta e, sob a trava da pessoa,
ler e comparar de novo antes de gravar (o que mudou no intervalo entra na conta).

- **Faltando** (`add_missing`): entra como estimado (`origin = 'auto'`) com o valor por cota
  e a data com. Assim acompanha a posição em toda escrita no ledger (`rescale_income`) e
  fica fora do imposto. O Yahoo não diz quando pagou: o pagamento vem da Massive (`paid`, só
  nos ativos dos EUA e com a chave configurada) ou fica na data-ex. Se ela não responder numa
  busca, vale o dia já gravado na anterior. Em dólar, o valor já desconta os 30% retidos nos
  EUA e o bruto fica ao lado; em reais, é o do histórico, sem descontar imposto.
- A cada pedido os estimados do Yahoo ficam iguais ao histórico e ao ledger de hoje: o que
  perdeu o sentido sai. Só mexe nos ativos que o Yahoo respondeu e no período pedido.
- Estimado que a pessoa excluiu não volta (`dismissed_keys`), nem com o código antigo.
- **Total fixo** (`fix`): só os lançamentos que a pessoa escolheu, e só se ainda forem
  corrigíveis (`CheckItem.fix_id`: rendimento de FII lançado à mão só com o total, com par
  certo e valor diferente). O do extrato e o que já é por cota nunca mudam aqui.
- **Data com** (`dated`: id e a data com que a pessoa viu): os lançamentos reais sem ela que a
  pessoa escolheu e que ainda têm a **mesma** proposta (`DateChange`, recalculada aqui com
  os dados de agora). Se o lançamento mudou desde a conferência e a proposta é outra (ou
  deixou de existir), nada é gravado nele. O pagamento é aceito inteiro (todos os ids) ou
  nenhum. Só a data com muda: valor, pagamento, bruto e origem ficam como estão.
"""

import uuid
from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.models import IncomeEventRow
from carteira.adapters.persistence.repositories import (
    AssetRepository,
    IncomeRepository,
    LedgerRepository,
    to_income_event,
)
from carteira.application.allocation import resolve_classes
from carteira.application.dedupe import b3_com_key, yahoo_key
from carteira.application.income import change_rows
from carteira.application.income_check import (
    CheckInput,
    DateChange,
    Dividends,
    PaymentDates,
    compare,
)
from carteira.application.limits import (
    MAX_HISTORY_INCOME_PER_USER,
    MAX_INCOME_PER_USER,
    ValueOutOfRangeError,
    check_income_ranges,
    require_room,
)
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.income_check import CheckItem, CheckStatus
from carteira.domain.income_estimates import com_date, nearby
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.ticker_alias import equivalents


@dataclass(frozen=True, slots=True)
class ApplyResult:
    created: int = 0  # estimados novos
    removed: int = 0  # estimados que perderam o sentido
    corrected: int = 0  # lançados à mão que passaram a ser por cota
    dated: int = 0  # lançamentos reais que ganharam a data com
    failed: list[str] = field(default_factory=list)  # sem resposta agora: nada mudou
    skipped: list[str] = field(default_factory=list)  # além do teto de ativos

    @property
    def changed(self) -> bool:
        return bool(self.created or self.removed or self.corrected or self.dated)


@dataclass(frozen=True, slots=True)
class Stores:
    ledger: LedgerRepository
    income: IncomeRepository
    assets: AssetRepository


def _fits(event: IncomeEvent) -> bool:
    try:
        check_income_ranges([event])
    except ValueOutOfRangeError:
        return False
    return True


def _events(
    assets: AssetRepository,
    user_id: uuid.UUID,
    items: Sequence[CheckItem],
    paid: PaymentDates,
    before: Mapping[str, date],
) -> list[tuple[IncomeEvent, date, Decimal | None]]:
    """O provento por cota de cada item, com a data com e o bruto (com retenção lá fora).
    `before`: o pagamento já gravado, que vale enquanto `paid` não disser outro."""
    classes = resolve_classes({(i.ticker, i.currency) for i in items}, assets.classes(user_id))
    found: list[tuple[IncomeEvent, date, Decimal | None]] = []
    for item in items:
        if item.ex_date is None or item.expected is None or item.expected.amount <= 0:
            continue
        fund = classes[item.ticker] is AssetClass.FIIS
        day = com_date(item.ex_date)
        known = max(item.ex_date, before.get(yahoo_key(item.ticker, day), item.ex_date))
        event = IncomeEvent(
            pay_date=paid.get(item.ticker, {}).get(item.ex_date, known),
            ticker=item.ticker,
            kind=IncomeKind.FII_INCOME if fund else IncomeKind.DIVIDEND,
            amount=item.expected,
            ex_date=day,
            quantity=item.quantity,
            per_share=item.per_share,
        )
        # Com o bruto: ele também precisa caber na coluna.
        if _fits(replace(event, gross=item.gross)):
            gross = None if item.gross is None else item.gross.amount
            found.append((event, day, gross))
    return found


def _reconcile(
    stores: Stores,
    user_id: uuid.UUID,
    data: CheckInput,
    missing: Sequence[CheckItem],
    checked: Iterable[str],
    *,
    paid: PaymentDates,
) -> tuple[int, int]:
    """Deixa os estimados do Yahoo iguais aos itens que faltam: (criados, removidos)."""
    aliases: Mapping[str, str] = stores.ledger.ticker_aliases(user_id)
    dismissed = stores.income.dismissed_keys(user_id)
    before = {view.dedupe_key: view.event.pay_date for view in data.yahoo}
    wanted: dict[str, tuple[IncomeEvent, Decimal | None]] = {}
    for event, day, gross in _events(stores.assets, user_id, missing, paid, before):
        codes = equivalents(aliases, event.ticker)
        marks = {yahoo_key(code, day) for code in codes}
        marks |= {b3_com_key(code, near) for code in codes for near in nearby(day)}
        if marks.isdisjoint(dismissed):
            wanted[yahoo_key(event.ticker, day)] = (event, gross)
    # Depois do fim escolhido, o que já está gravado fica como está e nada entra.
    late = {
        yahoo_key(item.ticker, com_date(item.ex_date))
        for item in missing
        if item.ex_date and data.end and item.ex_date > data.end
    }
    wanted = {key: found for key, found in wanted.items() if key not in late}
    answered = set(checked)
    stale: list[uuid.UUID] = []
    for view in data.yahoo:
        # Pela data com: o pagamento pode cair no período e a data-ex, antes dele.
        day = view.event.ex_date or view.event.pay_date
        if view.event.ticker not in answered or day < com_date(data.start):
            continue
        if view.dedupe_key in late or (data.end and day > data.end):
            continue
        if wanted.get(view.dedupe_key) == (view.event, view.gross_amount):
            del wanted[view.dedupe_key]
        else:
            stale.append(view.id)
    removed = stores.income.delete_ids(user_id, stale)
    require_room(stores.income.count_history(user_id), len(wanted), MAX_HISTORY_INCOME_PER_USER)
    require_room(stores.income.count(user_id), len(wanted), MAX_INCOME_PER_USER)
    created = stores.income.add_auto(
        user_id, [(event, gross, key) for key, (event, gross) in wanted.items()]
    )
    return created, removed


def _complete(
    stores: Stores,
    user_id: uuid.UUID,
    changes: Sequence[DateChange],
    chosen: Mapping[uuid.UUID, date],
) -> int:
    """Só a data com dos escolhidos cuja proposta de agora é a que a pessoa viu, com todos
    os lançamentos do pagamento. O que mudou desde a conferência (já datado, por cota, outro
    valor ou pagamento, outra data) fica como está."""
    wanted = {
        id_: change
        for change in changes
        if all(chosen.get(id_) == change.com_date for id_ in change.ids)
        for id_ in change.ids
    }
    if not wanted:
        return 0
    edits: list[tuple[IncomeEventRow, IncomeEvent]] = []
    for row in stores.income.list_rows(user_id):
        change = wanted.get(row.id)
        if change is None or row.ex_date is not None or row.per_share is not None:
            continue
        if row.origin == "auto" or change.com_date > row.pay_date:
            continue
        edits.append((row, replace(to_income_event(row), ex_date=change.com_date)))
    # Sem `typed`: o bruto (imposto retido) do lançamento é mantido.
    change_rows(stores.income, stores.ledger, user_id, edits, keep_history=True)
    return len(edits)


def _correct(
    stores: Stores, user_id: uuid.UUID, items: Sequence[CheckItem], chosen: Collection[uuid.UUID]
) -> int:
    """Os escolhidos passam a ser por cota, com a posição na data com. O que deixou de ser
    corrigível desde a conferência (mudou, saiu, o par não é mais certo) fica como está."""
    wanted = {item.fix_id: item for item in items if item.fix_id in chosen}
    if not wanted:
        return 0
    edits: list[tuple[IncomeEventRow, IncomeEvent]] = []
    for row in stores.income.list_rows(user_id):
        item = wanted.get(row.id)
        if item is None or item.ex_date is None or item.expected is None:
            continue
        if item.expected.amount <= 0:
            continue
        event = replace(
            item.events[0],
            amount=item.expected,
            ex_date=com_date(item.ex_date),
            quantity=item.quantity,
            per_share=item.per_share,
        )
        if _fits(event):
            edits.append((row, event))
    change_rows(stores.income, stores.ledger, user_id, edits, keep_history=True)
    return len(edits)


def apply_history(
    stores: Stores,
    user_id: uuid.UUID,
    data: CheckInput,
    dividends: Dividends,
    *,
    add_missing: bool,
    fix: Collection[uuid.UUID],
    dated: Mapping[uuid.UUID, date] | None = None,
    paid: PaymentDates | None = None,
) -> ApplyResult:
    """Grava o que a pessoa pediu. `data` foi lido nesta transação, já com a trava."""
    # Sem os estimados do Yahoo na conta: os que já existem contam como esperados.
    result = compare(data, dividends, with_yahoo=False, with_dates=bool(dated))
    corrected = _correct(stores, user_id, result.items, fix)
    completed = _complete(stores, user_id, result.dates, dated or {})
    created = removed = 0
    if add_missing:
        missing = [item for item in result.items if item.status is CheckStatus.MISSING]
        created, removed = _reconcile(
            stores, user_id, data, missing, result.checked, paid=paid or {}
        )
    return ApplyResult(created, removed, corrected, completed, result.failed, result.skipped)
