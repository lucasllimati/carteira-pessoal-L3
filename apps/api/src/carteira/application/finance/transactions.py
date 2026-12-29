"""Lançamentos de Finanças, regras de categoria e transferências (ADR 0014).

- Lançamento à mão: entra com a categoria escolhida ou, sem ela, a que as regras dão.
- Do arquivo (OFX): data, valor e descrição vêm do banco; só a categoria e a observação
  mudam. Sai desfazendo a importação.
- Categoria escolhida à mão nunca é trocada por regra. "Aplicar a parecidos" cria a
  regra ("descrição contém X") e reaplica a todos os lançamentos sem escolha manual.
- Transferência: os dois lados ligados (mesmo valor, sinais opostos, contas diferentes
  da mesma moeda) não contam como gasto nem receita.
"""

import json
import uuid
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.finance import NewTransaction, SplitLine
from carteira.adapters.persistence.models import (
    FinanceAccountRow,
    FinanceRuleRow,
    FinanceTransactionPartRow,
    FinanceTransactionRow,
)
from carteira.application.finance.accounts import (
    InvalidFinanceInputError,
    category_or_raise,
)
from carteira.application.finance.categorize import (
    apply_new_rules,
    drop_rule_rows,
    recompute,
    rules,
    unlink_groups,
)
from carteira.application.finance.context import (
    DESCRIPTION,
    NOTE,
    PATTERN,
    RELATED,
    REMINDER,
    RULE_TITLE,
    TITLE,
    Finance,
    FinanceConflictError,
    FinanceNotFoundError,
)
from carteira.application.limits import require_room
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.cards import billed_on, invoice_of, read_installment
from carteira.domain.finance.rules import MAX_PATTERN, suggest_pattern
from carteira.domain.finance.text import normalize
from carteira.domain.finance.transfers import Movement, suggest_transfers
from carteira.domain.ledger import require_business_date
from carteira.domain.money import Currency, Money

MAX_TRANSACTIONS = 50_000
MAX_RULES = 500
MAX_SUGGESTIONS = 200
MAX_DESCRIPTION = 200
MAX_NOTE = 500
MAX_TITLE = 80
MIN_PATTERN = 3
_LIMIT = Decimal("1e13")


@dataclass(frozen=True, slots=True)
class PartView:
    category_id: uuid.UUID
    subcategory_id: uuid.UUID | None
    amount: Decimal  # sem sinal


@dataclass(frozen=True, slots=True)
class TransactionView:
    id: uuid.UUID
    account_id: uuid.UUID
    posted_on: date
    amount: Money
    description: str
    note: str | None
    category_id: uuid.UUID | None
    category_source: str | None
    origin: str
    import_id: uuid.UUID | None
    transfer_id: uuid.UUID | None
    tags: tuple[str, ...] = ()
    reconciled: bool = False
    reimbursed: Decimal = Decimal(0)  # positivo: quanto está ligado a um reembolso
    own_share: Decimal | None = None  # gasto dividido: a parte da pessoa, positiva
    title: str | None = None  # o nome que a pessoa deu
    subcategory_id: uuid.UUID | None = None
    is_fixed: bool | None = None  # nulo = vale o da subcategoria
    parts: tuple[PartView, ...] = ()  # o que é de outra categoria
    installment: tuple[int, int] | None = None  # (5, 10)
    invoice: date | None = None  # cartão: o mês em que a fatura desta compra vence
    reference_on: date | None = None  # quando aconteceu de verdade; só informa
    reminder: str | None = None  # o que rever depois
    reminder_on: date | None = None
    related: tuple[str, ...] = ()  # quem tem a ver com ele; não divide nem cobra
    paid_with: str | None = None  # a forma que a pessoa disse; nulo = a do texto do banco


@dataclass(frozen=True, slots=True)
class TransactionInput:
    account_id: uuid.UUID
    posted_on: date
    amount: Decimal
    description: str
    note: str | None = None
    category_id: uuid.UUID | None = None


@dataclass(frozen=True, slots=True)
class CategorizeResult:
    rule_id: uuid.UUID | None
    recategorized: int


@dataclass(frozen=True, slots=True)
class TransferSuggestion:
    outgoing: TransactionView
    incoming: TransactionView


_MONTHS = (
    *("janeiro", "fevereiro", "março", "abril", "maio", "junho"),
    *("julho", "agosto", "setembro", "outubro", "novembro", "dezembro"),
)


def refuse_if_closed(fin: Finance, *days: date) -> None:
    """Mês fechado não ganha, não perde e não muda valor até a pessoa reabrir. Categoria, nome,
    ligação e etiqueta continuam livres: não mexem no saldo."""
    closed = {YearMonth.from_date(row.month) for row in fin.repo.closed_months(fin.user_id)}
    for month in sorted({YearMonth.from_date(day) for day in days} & closed):
        raise FinanceConflictError(
            f"{_MONTHS[month.month - 1].capitalize()} de {month.year} está fechado. "
            "Reabra o mês em Finanças, Saldo, para mudar."
        )


def _clean_text(raw: str, limit: int, label: str) -> str:
    text = " ".join("".join(ch for ch in raw if ch.isprintable()).split())
    if len(text) > limit:
        raise InvalidFinanceInputError(f"{label}: no máximo {limit} caracteres.")
    return text


def _check_amount(amount: Decimal) -> None:
    if amount == 0 or abs(amount) >= _LIMIT or amount != round(amount, 2):
        raise InvalidFinanceInputError("Valor diferente de zero, até 2 casas.")


def _invoice_month(
    row: FinanceTransactionRow, card: FinanceAccountRow, chosen: date | None
) -> date | None:
    """O mês em que vence a fatura desta linha; nulo fora de cartão com as duas datas."""
    if not card.closing_day or not card.due_day:
        return None
    days = {"closing_day": card.closing_day, "due_day": card.due_day}
    return date(*invoice_of(billed_on(row.posted_on, chosen, **days), **days).month, 1)


def set_invoice(fin: Finance, transaction_id: uuid.UUID, month: YearMonth | None) -> None:
    """A fatura em que a compra caiu de verdade; nulo volta à do fechamento. Só a vizinha: perto
    do fechamento, o banco pode pôr a compra numa ou na outra."""
    fin.repo.lock_user(fin.user_id)
    row = fin.repo.transaction(fin.user_id, transaction_id)
    if row is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    card = fin.repo.account(fin.user_id, row.account_id)
    own = _invoice_month(row, card, None) if card is not None else None
    if own is None or row.transfer_id is not None:
        raise FinanceConflictError(
            "Só uma compra em cartão com fechamento e vencimento tem fatura."
        )
    auto = YearMonth.from_date(own)
    if month is not None and month not in {auto.previous(), auto, auto.next()}:
        raise FinanceConflictError("Escolha a fatura do fechamento, a anterior ou a seguinte.")
    row.invoice_month = None if month in {None, auto} else month.first_day() if month else None
    fin.audit.record(fin.user_id, "finance.invoice_chosen", "fatura de uma compra")


def related_of(fin: Finance, row: FinanceTransactionRow) -> tuple[str, ...]:
    return tuple(json.loads(fin.open(RELATED, row.related))) if row.related else ()


def view(
    fin: Finance,
    row: FinanceTransactionRow,
    currency: Currency,
    linked: Mapping[uuid.UUID, Decimal] | None = None,
    parts: Iterable[FinanceTransactionPartRow] = (),
    *,
    card: FinanceAccountRow | None = None,
) -> TransactionView:
    description = fin.open(DESCRIPTION, row.description)
    installment = read_installment(description) if row.amount < 0 else None
    invoice = _invoice_month(row, card, row.invoice_month) if card is not None else None
    return TransactionView(
        id=row.id,
        account_id=row.account_id,
        posted_on=row.posted_on,
        amount=Money(row.amount, currency),
        description=description,
        note=fin.open(NOTE, row.note) if row.note else None,
        category_id=row.category_id,
        category_source=row.category_source,
        origin=row.origin,
        import_id=row.import_id,
        transfer_id=row.transfer_id,
        tags=tuple(row.tags or ()),
        reconciled=bool(row.reconciled),
        reimbursed=abs((linked or {}).get(row.id, Decimal(0))),
        own_share=row.own_share,
        title=fin.open(TITLE, row.title) if row.title else None,
        subcategory_id=row.subcategory_id,
        is_fixed=row.is_fixed,
        parts=tuple(PartView(p.category_id, p.subcategory_id, p.amount) for p in parts),
        # Sem a palavra parcela, "05/11" pode ser uma data.
        installment=(installment.number, installment.total)
        if installment and installment.explicit
        else None,
        invoice=invoice,
        reference_on=row.reference_on,
        reminder=fin.open(REMINDER, row.reminder) if row.reminder else None,
        reminder_on=row.reminder_on,
        paid_with=row.paid_with,
        related=related_of(fin, row),
    )


def _sealed(fin: Finance, label: str, old: bytes | None, text: str) -> bytes:
    """O mesmo texto fica como estava: cifrar de novo pareceria uma mudança no histórico."""
    return old if old is not None and fin.open(label, old) == text else fin.seal(label, text)


def set_title(fin: Finance, transaction_id: uuid.UUID, raw: str | None) -> None:
    """O nome que a pessoa dá ao lançamento; vazio volta ao do banco. A descrição fica como
    veio: é ela que evita duplicar na importação, casa com as regras e com os reembolsos."""
    text = " ".join((raw or "").split())
    if len(text) > MAX_TITLE:
        raise InvalidFinanceInputError(f"Nome: até {MAX_TITLE} caracteres.")
    fin.repo.lock_user(fin.user_id)
    row = fin.repo.transaction(fin.user_id, transaction_id)
    if row is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    row.title = _sealed(fin, TITLE, row.title, text) if text else None
    fin.audit.record(fin.user_id, "finance.transaction_titled", "nome de um lançamento")


def currencies(fin: Finance) -> dict[uuid.UUID, Currency]:
    return {row.id: Currency(row.currency) for row in fin.repo.accounts(fin.user_id)}


def list_transactions(
    fin: Finance,
    *,
    start: date,
    end: date,
    account_id: uuid.UUID | None = None,
    category_id: uuid.UUID | None = None,
    uncategorized: bool = False,
) -> list[TransactionView]:
    """Os lançamentos de um período (obrigatório): decifra só o que cai nele. A
    exportação, que precisa de tudo, usa `all_transactions`."""
    money, linked = currencies(fin), fin.repo.linked_amounts(fin.user_id)
    accounts = {row.id: row for row in fin.repo.accounts(fin.user_id)}
    parts = fin.repo.parts(fin.user_id)
    found: list[TransactionView] = []
    for row in fin.repo.transactions(fin.user_id, start=start, end=end, account_id=account_id):
        cut = parts.get(row.id, [])
        if category_id is not None and category_id not in {
            row.category_id,
            *(part.category_id for part in cut),
        }:
            continue
        if uncategorized and (row.category_id is not None or row.transfer_id is not None):
            continue
        found.append(
            view(fin, row, money[row.account_id], linked, cut, card=accounts[row.account_id])
        )
    return found


def all_transactions(fin: Finance) -> list[TransactionView]:
    """Todo o histórico decifrado: só para a exportação dos dados da pessoa (LGPD)."""
    money, parts = currencies(fin), fin.repo.parts(fin.user_id)
    return [
        view(fin, row, money[row.account_id], None, parts.get(row.id, ()))
        for row in fin.repo.transactions(fin.user_id)
    ]


def create_transaction(fin: Finance, data: TransactionInput) -> uuid.UUID:
    require_business_date(data.posted_on, "data")
    _check_amount(data.amount)
    description = _clean_text(data.description, MAX_DESCRIPTION, "Descrição")
    if not description:
        raise InvalidFinanceInputError("Informe uma descrição.")
    note = _clean_text(data.note, MAX_NOTE, "Observação") if data.note else None
    fin.repo.lock_user(fin.user_id)
    if fin.repo.account(fin.user_id, data.account_id) is None:
        raise FinanceNotFoundError("Conta não encontrada.")
    refuse_if_closed(fin, data.posted_on)
    require_room(fin.repo.count_transactions(fin.user_id), 1, MAX_TRANSACTIONS)
    if data.category_id is not None:
        category_or_raise(fin, data.category_id)
    [created] = fin.repo.add_transactions(
        fin.user_id,
        None,
        [
            NewTransaction(
                account_id=data.account_id,
                posted_on=data.posted_on,
                amount=data.amount,
                description=fin.seal(DESCRIPTION, description),
                note=fin.seal(NOTE, note) if note else None,
                dedupe_key=fin.mac("finance-dedupe", f"manual|{uuid.uuid4()}"),
                origin="manual",
                category_id=data.category_id,
                category_source="manual" if data.category_id else None,
            )
        ],
    )
    recompute(fin, [_row_or_raise(fin, created)])  # a regra que vale nele
    fin.audit.record(fin.user_id, "finance.transaction_created", "lançamento à mão")
    return created


def _row_or_raise(fin: Finance, transaction_id: uuid.UUID) -> FinanceTransactionRow:
    row = fin.repo.transaction(fin.user_id, transaction_id)
    if row is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")
    return row


def _split_lines(
    fin: Finance, row: FinanceTransactionRow, data: TransactionInput
) -> list[SplitLine]:
    """A linha que acompanha esta compra, se ela foi separada de uma fatura: o dia e a conta
    mudam juntos; o valor, não."""
    found = [line for line in fin.repo.split_lines(fin.user_id) if line.purchase_id == row.id]
    if found and data.amount != row.amount:
        raise FinanceConflictError(
            "Esta compra foi separada de uma fatura. Para mudar o valor, exclua e separe de novo."
        )
    where = (data.posted_on, data.account_id)
    if row.split_purchase_id is not None and where != (row.posted_on, row.account_id):
        raise FinanceConflictError("Esta linha acompanha a compra separada da fatura: mude lá.")
    return found


def update_transaction(fin: Finance, transaction_id: uuid.UUID, data: TransactionInput) -> None:
    """Corrige um lançamento à mão (os do arquivo só mudam categoria e observação)."""
    require_business_date(data.posted_on, "data")
    _check_amount(data.amount)
    description = _clean_text(data.description, MAX_DESCRIPTION, "Descrição")
    if not description:
        raise InvalidFinanceInputError("Informe uma descrição.")
    note = _clean_text(data.note, MAX_NOTE, "Observação") if data.note else None
    fin.repo.lock_user(fin.user_id)
    row = _row_or_raise(fin, transaction_id)
    if row.origin != "manual":
        raise FinanceConflictError(
            "Lançamento do arquivo: data, valor e descrição vêm do banco. Mude a categoria "
            "ou a observação, ou desfaça a importação."
        )
    if row.transfer_id is not None and (
        data.amount != row.amount or data.account_id != row.account_id
    ):
        raise FinanceConflictError("Desfaça a transferência antes de mudar valor ou conta.")
    target = fin.repo.account(fin.user_id, data.account_id)
    if target is None:
        raise FinanceNotFoundError("Conta não encontrada.")
    if target.currency != currencies(fin)[row.account_id]:
        raise FinanceConflictError("A conta nova tem outra moeda: lance de novo nela.")
    if (data.amount, data.posted_on, data.account_id) != (
        row.amount,
        row.posted_on,
        row.account_id,
    ):
        refuse_if_closed(fin, row.posted_on, data.posted_on)
    split = _split_lines(fin, row, data)
    if data.amount != row.amount:
        refuse_if_reimbursed(fin, [row.id], "mudar o valor")
        refuse_if_shared([row], "mudar o valor")
        if sum(p.amount for p in fin.repo.parts(fin.user_id, [row.id]).get(row.id, [])) >= abs(
            data.amount
        ):
            raise FinanceConflictError("As partes somam mais que o valor novo: mude-as antes.")
    changes: dict[str, object] = {
        "account_id": data.account_id,
        "posted_on": data.posted_on,
        "amount": data.amount,
        "description": _sealed(fin, DESCRIPTION, row.description, description),
        "note": _sealed(fin, NOTE, row.note, note) if note else None,
    }
    if data.category_id is not None and row.transfer_id is None:
        category_or_raise(fin, data.category_id)
        changes |= {"category_id": data.category_id, "category_source": "manual"}
        if data.category_id != row.category_id:
            changes["subcategory_id"] = None
    fin.repo.update_transaction(fin.user_id, transaction_id, changes)
    for line in split:
        fin.repo.update_transaction(
            fin.user_id, line.id, {"account_id": data.account_id, "posted_on": data.posted_on}
        )
    if row.category_source != "manual" and data.category_id is None:
        recompute(fin, [row])  # descrição ou valor novos: a regra pode ser outra
    fin.audit.record(fin.user_id, "finance.transaction_updated", "lançamento à mão")


def categorize(
    fin: Finance,
    transaction_id: uuid.UUID,
    category_id: uuid.UUID | None,
    *,
    note: str | None = None,
    keep_note: bool = True,
    keep_rule: bool = False,
) -> None:
    """Categoria escolhida à mão (nula = volta a valer a regra) e a observação. Com
    `keep_rule`, a categoria segue como a regra deixou."""
    fin.repo.lock_user(fin.user_id)
    row = _row_or_raise(fin, transaction_id)
    if not keep_rule:
        _choose(fin, row, category_id)
    if not keep_note:
        text = _clean_text(note or "", MAX_NOTE, "Observação")
        fin.repo.update_transaction(
            fin.user_id,
            transaction_id,
            {"note": _sealed(fin, NOTE, row.note, text) if text else None},
        )
    if category_id is None:
        recompute(fin, [row])  # sem escolha manual: volta a valer a regra
    fin.audit.record(fin.user_id, "finance.transaction_categorized", "categoria escolhida")


def _choose(fin: Finance, row: FinanceTransactionRow, category_id: uuid.UUID | None) -> None:
    if row.transfer_id is not None and category_id is not None:
        raise FinanceConflictError("Transferência não tem categoria: desfaça-a antes.")
    if category_id is not None:
        category_or_raise(fin, category_id)
    if category_id is None:
        fin.repo.set_parts(fin.user_id, row.id, [])  # sem a do que sobra, não há partes
    fin.repo.set_category(fin.user_id, [row.id], category_id, "manual" if category_id else None)


def rule_from(
    fin: Finance,
    transaction_id: uuid.UUID,
    category_id: uuid.UUID,
    pattern: str | None = None,
    *,
    details: bool = False,
) -> CategorizeResult:
    """ "Aplicar a parecidos": a categoria neste lançamento e a regra "descrição contém X"
    (X = a descrição sem os números que mudam, ou o texto dado), valendo para os outros. Com
    `details`, a regra leva também o nome e as etiquetas deste lançamento."""
    fin.repo.lock_user(fin.user_id)
    row = _row_or_raise(fin, transaction_id)
    _choose(fin, row, category_id)
    description = fin.open(DESCRIPTION, row.description)
    rule_id = _add_rule(
        fin, pattern or suggest_pattern(description), category_id, row, details=details
    )
    changed = apply_new_rules(fin, [rule for rule in rules(fin) if rule.id == rule_id])
    fin.audit.record(fin.user_id, "finance.transaction_categorized", "categoria escolhida")
    return CategorizeResult(rule_id, changed)


def _add_rule(
    fin: Finance, raw: str, category_id: uuid.UUID, like: FinanceTransactionRow, *, details: bool
) -> uuid.UUID:
    text = normalize(raw)[:MAX_PATTERN].strip()
    if len(text) < MIN_PATTERN:
        raise InvalidFinanceInputError(f"Texto da regra: pelo menos {MIN_PATTERN} caracteres.")
    require_room(fin.repo.count_rules(fin.user_id), 1, MAX_RULES)
    row = fin.repo.add_rule(
        FinanceRuleRow(
            user_id=fin.user_id,
            pattern=fin.seal(PATTERN, text),
            category_id=category_id,
            title=fin.seal(RULE_TITLE, fin.open(TITLE, like.title))
            if details and like.title
            else None,
            subcategory_id=like.subcategory_id,
            tags=list(like.tags) if details else [],
            reconciled=False,
        )
    )
    fin.audit.record(fin.user_id, "finance.rule_created", "regra de categoria")
    return row.id


def delete_rule(fin: Finance, rule_id: uuid.UUID) -> int:
    """Apaga a regra e reaplica as que sobraram (o que ela categorizou volta a valer as
    outras ou fica sem categoria). Devolve quantos lançamentos mudaram."""
    fin.repo.lock_user(fin.user_id)
    gone = next((r for r in rules(fin) if r.id == rule_id), None)
    if gone is None or not fin.repo.delete_rule(fin.user_id, rule_id):
        raise FinanceNotFoundError("Regra não encontrada.")
    fin.audit.record(fin.user_id, "finance.rule_deleted", "regra de categoria")
    return drop_rule_rows(fin, gone)


def delete_transaction(fin: Finance, transaction_id: uuid.UUID) -> None:
    fin.repo.lock_user(fin.user_id)
    row = _row_or_raise(fin, transaction_id)
    if row.origin not in {"manual", "bank"}:
        raise FinanceConflictError(
            "Lançamento do arquivo sai desfazendo a importação (o banco o traria de volta)."
        )
    refuse_if_closed(fin, row.posted_on)
    if row.split_purchase_id is not None:
        raise FinanceConflictError(
            "Esta linha acompanha uma compra separada da fatura: exclua a compra e ela sai junto."
        )
    if row.transfer_id is not None:
        unlink_groups(fin, [row.transfer_id])
    parts = fin.repo.parts(fin.user_id, [transaction_id]).get(transaction_id, [])
    fin.repo.keep_deleted(fin.user_id, [row, *parts])
    fin.repo.delete_transaction(fin.user_id, transaction_id)
    fin.audit.record(fin.user_id, "finance.transaction_deleted", "lançamento apagado")


# --- Transferências ---------------------------------------------------------------


def suggested_pairs(
    fin: Finance, start: date | None, end: date | None
) -> tuple[dict[uuid.UUID, FinanceTransactionRow], list[tuple[uuid.UUID, uuid.UUID]]]:
    money, linked = currencies(fin), fin.repo.linked_amounts(fin.user_id)
    rows = {
        row.id: row
        for row in fin.repo.transactions(fin.user_id, start=start, end=end)
        if row.transfer_id is None
        and row.category_source != "manual"
        and row.id not in linked
        and row.own_share is None
    }
    movements = [
        Movement(r.id, r.account_id, r.posted_on, r.amount, money[r.account_id].value)
        for r in rows.values()
    ]
    return rows, suggest_transfers(movements)


def count_transfer_suggestions(fin: Finance, *, start: date, end: date) -> int:
    """Quantos pares há, sem decifrar nada (para o aviso do resumo)."""
    return len(suggested_pairs(fin, start, end)[1])


def transfer_suggestions(
    fin: Finance, *, start: date | None = None, end: date | None = None
) -> list[TransferSuggestion]:
    """Pares sugeridos entre `start` e `end` (a janela limita o trabalho; o pareamento é
    linear), só na mesma moeda e fora dos lançamentos com categoria escolhida à mão. No
    máximo `MAX_SUGGESTIONS` (só esses são decifrados)."""
    money = currencies(fin)
    rows, pairs = suggested_pairs(fin, start, end)
    return [
        TransferSuggestion(
            view(fin, rows[out], money[rows[out].account_id]),
            view(fin, rows[inn], money[rows[inn].account_id]),
        )
        for out, inn in pairs[:MAX_SUGGESTIONS]
    ]


def refuse_if_reimbursed(fin: Finance, ids: Iterable[uuid.UUID], action: str) -> None:
    linked = fin.repo.linked_amounts(fin.user_id)
    if any(key in linked for key in ids):
        raise FinanceConflictError(f"Desfaça o reembolso ligado antes de {action}.")


def refuse_if_shared(rows: Iterable[FinanceTransactionRow], action: str) -> None:
    if any(row.own_share is not None for row in rows):
        raise FinanceConflictError(f"Desfaça a divisão do gasto antes de {action}.")


def link_transfer(fin: Finance, first: uuid.UUID, second: uuid.UUID) -> uuid.UUID:
    fin.repo.lock_user(fin.user_id)
    a, b = _row_or_raise(fin, first), _row_or_raise(fin, second)
    money = currencies(fin)
    if (
        a.id == b.id
        or a.account_id == b.account_id
        or a.amount != -b.amount
        or money[a.account_id] != money[b.account_id]
    ):
        raise FinanceConflictError(
            "Transferência: o mesmo valor saindo de uma conta e entrando em outra, na mesma moeda."
        )
    if a.transfer_id is not None or b.transfer_id is not None:
        raise FinanceConflictError("Um dos lançamentos já é de uma transferência.")
    refuse_if_reimbursed(fin, [a.id, b.id], "marcar como transferência")
    refuse_if_shared([a, b], "marcar como transferência")
    group = fin.repo.link_transfer(fin.user_id, [a.id, b.id])
    fin.audit.record(fin.user_id, "finance.transfer_linked", "transferência")
    return group


def unlink_transfer(fin: Finance, group: uuid.UUID) -> None:
    fin.repo.lock_user(fin.user_id)
    if unlink_groups(fin, [group]) == 0:
        raise FinanceNotFoundError("Transferência não encontrada.")
    fin.audit.record(fin.user_id, "finance.transfer_unlinked", "transferência")
