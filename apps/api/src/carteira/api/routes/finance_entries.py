"""Criar e editar um lançamento por inteiro, sempre da pessoa da sessão.

- `GET /finance/entries/{id}`: o lançamento, as ligações e quem deve uma parte.
- `POST /finance/entries`: novo, com parcelas ou repetição.
- `POST /finance/entries/phrase`: lê "mercado 120 ontem" para preencher um novo; não grava nada.
- `PUT /finance/entries/{id}`: tudo de uma vez; do banco, data, valor, conta e texto não mudam.
- `PUT /finance/entries/several`: a mesma mudança em vários, todos ou nenhum.
- `PUT /finance/entries/fields`: cada um fica com os campos que vieram (a tabela e o desfazer).
- `GET /finance/entry-links?month=`: a que cada lançamento do mês (ou do ano) está ligado.
- `GET /finance/month-links?month=`: quantos vínculos o mês tem; `POST .../clear` limpa os tipos
  pedidos, e o resto do lançamento fica.
- `GET`/`POST /finance/subcategories`, `PUT`/`DELETE /finance/subcategories/{id}`.
- `GET /finance/starter`: as subcategorias prontas e o que a pessoa já tem; `POST` cria as
  escolhidas e, com `fill`, põe a subcategoria no que já está no app (só onde falta).
- `PUT /finance/categories/{id}/nature`: para que serve a categoria.

De outra pessoa = 404. Anti-CSRF no roteador inteiro.
"""

import uuid
from datetime import date
from decimal import Decimal
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel, Field

from carteira.api.deps import Today, require_web_client
from carteira.api.routes.finance import (
    Amount,
    CreatedOut,
    Fin,
    RuleOut,
    TransactionOut,
    calendar_month,
    finance_errors,
    rule_out,
    transaction_out,
)
from carteira.api.routes.finance_payables import PayableOut, payable_out
from carteira.application.finance import (
    editor,
    entry_reminders,
    month_links,
    payables,
    phrase,
    receivables,
    starter,
    subcategories,
)
from carteira.application.finance.transactions import (
    MAX_DESCRIPTION,
    MAX_NOTE,
    MAX_TITLE,
    TransactionInput,
)
from carteira.domain.finance.cards import MAX_INSTALLMENTS, MIN_INSTALLMENTS
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.finance.guide import subcategory_help
from carteira.domain.finance.nature import Nature
from carteira.domain.finance.payment_way import PaymentWay
from carteira.domain.finance.phrase import MAX_PHRASE

router = APIRouter(prefix="/finance", tags=["finanças"], dependencies=[Depends(require_web_client)])

_NO_CONTENT = status.HTTP_204_NO_CONTENT
Positive = Annotated[Decimal, Field(gt=0, max_digits=15, decimal_places=2)]


type SaidWay = PaymentWay | Literal["auto"]


def said_way(value: SaidWay | None) -> PaymentWay | Literal[False] | None:
    """O pedido no que o caso de uso entende: falso = deixa como está; nulo = a do banco."""
    if value is None:
        return False
    return None if value == "auto" else value


class PartIn(BaseModel):
    category_id: uuid.UUID
    subcategory_id: uuid.UUID | None = None
    amount: Positive


EntryDay = Annotated[date, Field(ge=date(2000, 1, 1), le=date(2099, 12, 31))]


class PersonIn(BaseModel):
    who: str = Field(min_length=1, max_length=receivables.MAX_WHO)
    amount: Positive
    remind_on: EntryDay
    note: Annotated[str, Field(max_length=receivables.MAX_NOTE)] | None = None


class LinkIn(BaseModel):
    other_id: uuid.UUID
    amount: Positive | None = None
    who: Annotated[str, Field(max_length=60)] | None = None  # quem pagou, na ligação nova


class MissingIn(BaseModel):
    """O outro lado que ainda não está no app: entra já ligado a este lançamento."""

    account_id: uuid.UUID
    posted_on: date
    amount: Positive
    description: str = Field(min_length=1, max_length=MAX_DESCRIPTION)
    # Quanto dele esta ligação cobre.
    link: Positive
    category_id: uuid.UUID | None = None
    subcategory_id: uuid.UUID | None = None
    note: Annotated[str, Field(max_length=MAX_NOTE)] | None = None
    who: Annotated[str, Field(min_length=1, max_length=receivables.MAX_WHO)] | None = None
    # O que não voltou fica a receber de `who`, com lembrete neste dia.
    rest_on: EntryDay | None = None
    # O pagamento de fatura, já contado como gasto, em que esta compra está.
    payment_id: uuid.UUID | None = None


class DebtIn(BaseModel):
    """Uma compra de outra pessoa que este lançamento paga: já anotada (`id`) ou nova."""

    amount: Positive
    id: uuid.UUID | None = None
    who: Annotated[str, Field(min_length=1, max_length=payables.MAX_WHO)] | None = None
    note: Annotated[str, Field(max_length=payables.MAX_NOTE)] | None = None
    bought_on: EntryDay | None = None


class ReminderIn(BaseModel):
    """Texto vazio tira o lembrete."""

    text: str = Field(max_length=entry_reminders.MAX_REMINDER)
    on: EntryDay | None = None


class BaseIn(BaseModel):
    """O que só o lançamento à mão muda."""

    account_id: uuid.UUID
    posted_on: date
    amount: Amount
    description: str = Field(min_length=1, max_length=MAX_DESCRIPTION)

    def to_input(self) -> TransactionInput:
        return TransactionInput(self.account_id, self.posted_on, self.amount, self.description)


class EntryIn(BaseModel):
    base: BaseIn | None = None
    title: Annotated[str, Field(max_length=MAX_TITLE)] | None = None
    category_id: uuid.UUID | None = None
    subcategory_id: uuid.UUID | None = None
    is_fixed: bool | None = None
    note: Annotated[str, Field(max_length=MAX_NOTE)] | None = None
    tags: list[Annotated[str, Field(max_length=60)]] = Field(default=[], max_length=20)
    reconciled: bool = False
    parts: list[PartIn] = Field(default=[], max_length=editor.MAX_PARTS)
    # Nulo = deixa como está.
    people: Annotated[list[PersonIn], Field(max_length=20)] | None = None
    links: Annotated[list[LinkIn], Field(max_length=editor.MAX_LINKS)] | None = None
    missing: list[MissingIn] = Field(default=[], max_length=editor.MAX_MISSING)
    # Quando aconteceu de verdade, se não foi no dia do lançamento.
    reference_on: EntryDay | None = None
    # Nulo = deixa como está.
    debts: Annotated[list[DebtIn], Field(max_length=payables.MAX_DEBTS)] | None = None
    reminder: ReminderIn | None = None
    # Vários com a mesma grafia contam uma vez: o teto de verdade é o do caso de uso.
    related: Annotated[list[Annotated[str, Field(max_length=80)]], Field(max_length=20)] | None = (
        None
    )

    # "auto" volta à do texto do banco; nulo = deixa como está.
    paid_with: SaidWay | None = None

    def details(self) -> editor.Details:
        return editor.Details(
            title=self.title,
            category_id=self.category_id,
            subcategory_id=self.subcategory_id,
            is_fixed=self.is_fixed,
            note=self.note,
            tags=self.tags,
            reconciled=self.reconciled,
            parts=[editor.Part(p.category_id, p.subcategory_id, p.amount) for p in self.parts],
            people=None
            if self.people is None
            else [
                receivables.PersonShare(p.who, p.amount, p.remind_on, p.note) for p in self.people
            ],
            links=None
            if self.links is None
            else [editor.LinkInput(item.other_id, item.amount, item.who) for item in self.links],
            missing=[editor.MissingEntry(**item.model_dump()) for item in self.missing],
            reference_on=self.reference_on,
            debts=None
            if self.debts is None
            else [payables.DebtInput(**item.model_dump()) for item in self.debts],
            reminder=None if self.reminder is None else (self.reminder.text, self.reminder.on),
            related=self.related,
            paid_with=said_way(self.paid_with),
        )


class InstallmentsIn(BaseModel):
    """O valor do lançamento é o total da compra."""

    kind: Literal["installments"]
    count: int = Field(ge=MIN_INSTALLMENTS, le=MAX_INSTALLMENTS)
    number: int = Field(default=1, ge=1, le=MAX_INSTALLMENTS)


class EveryIn(BaseModel):
    kind: Literal["every"]
    months: int = Field(ge=1, le=60)
    end: Annotated[str, Field(pattern=r"^\d{4}-\d{2}$")] | None = None


class NewEntryIn(EntryIn):
    base: BaseIn
    repeat: Annotated[InstallmentsIn | EveryIn, Field(discriminator="kind")] | None = None


class LinkOut(BaseModel):
    id: uuid.UUID
    other: TransactionOut
    amount: str


class PersonOut(BaseModel):
    who: str
    amount: str
    remind_on: date
    note: str | None


class EntryOut(BaseModel):
    transaction: TransactionOut
    links: list[LinkOut]
    people: list[PersonOut]
    # Compra separada de uma fatura: o pagamento de que ela saiu.
    payment: TransactionOut | None
    # O que a pessoa devia e este lançamento pagou.
    debts: list[PayableOut]
    # A regra que vale nele: a tela mostra quando a escolha da pessoa é outra.
    rule: RuleOut | None


@router.get("/entries/{transaction_id}")
def get_entry(transaction_id: uuid.UUID, fin: Fin) -> EntryOut:
    with finance_errors():
        found = editor.entry(fin, transaction_id)
    return EntryOut(
        transaction=transaction_out(found.transaction),
        links=[
            LinkOut(id=item.id, other=transaction_out(item.other), amount=f"{item.amount:.2f}")
            for item in found.links
        ],
        people=[
            PersonOut(who=p.who, amount=f"{p.amount:.2f}", remind_on=p.remind_on, note=p.note)
            for p in found.people
        ],
        payment=transaction_out(found.payment) if found.payment else None,
        debts=[payable_out(item) for item in found.debts],
        rule=rule_out(found.rule) if found.rule else None,
    )


@router.post("/entries", status_code=status.HTTP_201_CREATED)
def create_entry(body: NewEntryIn, fin: Fin) -> CreatedOut:
    repeat: editor.Installments | editor.Every | None = None
    if isinstance(body.repeat, InstallmentsIn):
        repeat = editor.Installments(body.repeat.count, body.repeat.number)
    elif body.repeat is not None:
        end = calendar_month(body.repeat.end) if body.repeat.end else None
        repeat = editor.Every(body.repeat.months, end)
    with finance_errors():
        return CreatedOut(id=editor.create_entry(fin, body.base.to_input(), body.details(), repeat))


class PhraseIn(BaseModel):
    """No corpo, e não no endereço: a frase pode ter o nome de alguém."""

    text: str = Field(min_length=1, max_length=MAX_PHRASE)


class PhraseOut(BaseModel):
    name: str
    amount: str | None  # sem sinal; o total da compra
    direction: Literal["in", "out"]
    posted_on: date
    account_id: uuid.UUID | None  # nulo: a frase não diz e o app não tem certeza
    category_id: uuid.UUID | None
    subcategory_id: uuid.UUID | None
    installments: int | None
    paid_with: PaymentWay | None
    amount_from_last: bool  # a frase não tinha valor: é o do último
    last: TransactionOut | None  # o último com o mesmo nome
    similar: TransactionOut | None  # o mesmo valor em dias próximos: pode já ser este


@router.post("/entries/phrase")
def read_phrase(body: PhraseIn, fin: Fin, today: Today) -> PhraseOut:
    with finance_errors():
        found = phrase.read_entry_phrase(fin, body.text, today)
    return PhraseOut(
        name=found.name,
        amount=None if found.amount is None else f"{found.amount:.2f}",
        direction="in" if found.incoming else "out",
        posted_on=found.posted_on,
        account_id=found.account_id,
        category_id=found.category_id,
        subcategory_id=found.subcategory_id,
        installments=found.installments,
        paid_with=found.paid_with,
        amount_from_last=found.amount_from_last,
        last=transaction_out(found.last) if found.last else None,
        similar=transaction_out(found.similar) if found.similar else None,
    )


class SeveralIn(BaseModel):
    """Nulo = fica como está."""

    ids: list[uuid.UUID] = Field(min_length=1, max_length=500)
    category_id: uuid.UUID | None = None
    subcategory_id: uuid.UUID | None = None
    is_fixed: bool | None = None
    reconciled: bool | None = None
    add_tags: list[Annotated[str, Field(max_length=60)]] = Field(default=[], max_length=5)
    paid_with: SaidWay | None = None  # "auto" volta à do texto do banco


# Antes de `/entries/{transaction_id}`, que tomaria "several" por um id.
@router.put("/entries/several", status_code=_NO_CONTENT)
def update_several(body: SeveralIn, fin: Fin) -> Response:
    changes = editor.Changes(
        category_id=body.category_id,
        subcategory_id=body.subcategory_id,
        is_fixed=body.is_fixed,
        reconciled=body.reconciled,
        add_tags=tuple(body.add_tags),
        paid_with=said_way(body.paid_with),
    )
    with finance_errors():
        editor.update_several(fin, body.ids, changes)
    return Response(status_code=_NO_CONTENT)


class FieldsIn(BaseModel):
    id: uuid.UUID
    category_id: uuid.UUID | None
    category_source: Literal["rule", "manual", "auto"] | None
    subcategory_id: uuid.UUID | None
    is_fixed: bool | None
    reconciled: bool
    tags: list[Annotated[str, Field(max_length=60)]] = Field(max_length=20)
    title: Annotated[str, Field(max_length=MAX_TITLE)] | None
    paid_with: SaidWay | None = None  # nulo = deixa como está

    def fields(self) -> editor.Fields:
        values = self.model_dump(exclude={"paid_with"})
        return editor.Fields(**values, paid_with=said_way(self.paid_with))


class SeveralFieldsIn(BaseModel):
    items: list[FieldsIn] = Field(min_length=1, max_length=500)


@router.put("/entries/fields", status_code=_NO_CONTENT)
def set_entry_fields(body: SeveralFieldsIn, fin: Fin) -> Response:
    with finance_errors():
        editor.set_fields(fin, [item.fields() for item in body.items])
    return Response(status_code=_NO_CONTENT)


class EntryLinkOut(BaseModel):
    transaction_id: uuid.UUID
    kind: Literal["transfer", "refund"]
    other: TransactionOut
    amount: str


@router.get("/entry-links")
def list_entry_links(
    *,
    fin: Fin,
    month: Annotated[str, Query(pattern=r"^\d{4}-\d{2}$")],
    whole_year: bool = False,
) -> list[EntryLinkOut]:
    period = calendar_month(month)
    start, end = period.first_day(), period.last_day()
    if whole_year:
        start, end = date(period.year, 1, 1), date(period.year, 12, 31)
    with finance_errors():
        return [
            EntryLinkOut(
                transaction_id=item.transaction_id,
                kind=item.kind,
                other=transaction_out(item.other),
                amount=f"{item.amount:.2f}",
            )
            for item in editor.period_links(fin, start, end)
        ]


class MonthLinksOut(BaseModel):
    refund: int
    transfer: int
    money: int  # resgate da caixinha ou entrada escolhida para uma compra
    checked: int


class ClearLinksIn(BaseModel):
    month: str = Field(pattern=r"^\d{4}-\d{2}$")
    kinds: list[Literal["refund", "transfer", "money", "checked"]] = Field(
        min_length=1, max_length=4
    )


class ClearedOut(BaseModel):
    cleared: int


@router.get("/month-links")
def count_month_links(
    fin: Fin, month: Annotated[str, Query(pattern=r"^\d{4}-\d{2}$")]
) -> MonthLinksOut:
    counts = month_links.month_links(fin, calendar_month(month)).counts()
    return MonthLinksOut(
        refund=counts["refund"],
        transfer=counts["transfer"],
        money=counts["money"],
        checked=counts["checked"],
    )


@router.post("/month-links/clear")
def clear_month_links(body: ClearLinksIn, fin: Fin) -> ClearedOut:
    with finance_errors():
        cleared = month_links.clear_month_links(fin, calendar_month(body.month), set(body.kinds))
    return ClearedOut(cleared=cleared)


@router.put("/entries/{transaction_id}", status_code=_NO_CONTENT)
def update_entry(transaction_id: uuid.UUID, body: EntryIn, fin: Fin) -> Response:
    with finance_errors():
        editor.update_entry(
            fin, transaction_id, body.details(), body.base.to_input() if body.base else None
        )
    return Response(status_code=_NO_CONTENT)


# --- Subcategorias --------------------------------------------------------------------


class SubcategoryIn(BaseModel):
    name: str = Field(min_length=1, max_length=subcategories.MAX_NAME)
    nature: Nature | None = None  # nulo = a da categoria
    is_fixed: bool = False

    def to_input(self) -> subcategories.SubcategoryInput:
        return subcategories.SubcategoryInput(self.name, self.nature, self.is_fixed)


class SubcategoryNewIn(SubcategoryIn):
    category_id: uuid.UUID


class SubcategoryOut(BaseModel):
    id: uuid.UUID
    category_id: uuid.UUID
    name: str
    nature: str | None
    is_fixed: bool
    help: str | None  # quando usar; nulo na que a pessoa criou


class NatureIn(BaseModel):
    nature: Nature | None


@router.get("/subcategories")
def list_subcategories(fin: Fin) -> list[SubcategoryOut]:
    with finance_errors():
        helps = subcategories.helps(fin)
        return [
            SubcategoryOut(
                id=row.id,
                category_id=row.category_id,
                name=row.name,
                nature=row.nature,
                is_fixed=row.is_fixed,
                help=helps.get(row.id),
            )
            for row in subcategories.list_subcategories(fin)
        ]


@router.post("/subcategories", status_code=status.HTTP_201_CREATED)
def create_subcategory(body: SubcategoryNewIn, fin: Fin) -> CreatedOut:
    with finance_errors():
        return CreatedOut(
            id=subcategories.create_subcategory(fin, body.category_id, body.to_input())
        )


@router.put("/subcategories/{subcategory_id}", status_code=_NO_CONTENT)
def update_subcategory(subcategory_id: uuid.UUID, body: SubcategoryIn, fin: Fin) -> Response:
    with finance_errors():
        subcategories.update_subcategory(fin, subcategory_id, body.to_input())
    return Response(status_code=_NO_CONTENT)


@router.delete("/subcategories/{subcategory_id}", status_code=_NO_CONTENT)
def delete_subcategory(subcategory_id: uuid.UUID, fin: Fin) -> Response:
    with finance_errors():
        subcategories.delete_subcategory(fin, subcategory_id)
    return Response(status_code=_NO_CONTENT)


class StarterKey(BaseModel):
    kind: CategoryKind
    category: str = Field(min_length=1, max_length=60)
    name: str = Field(min_length=1, max_length=subcategories.MAX_NAME)


class StarterOut(StarterKey):
    is_fixed: bool
    has_category: bool  # falsa: escolher cria também a categoria
    owned: bool
    help: str | None  # quando usar


class StarterIn(BaseModel):
    items: list[StarterKey] = Field(max_length=subcategories.MAX_SUBCATEGORIES)
    fill: bool = False


class StarterDone(BaseModel):
    created: int
    filled: int


@router.get("/starter")
def list_starters(fin: Fin) -> list[StarterOut]:
    with finance_errors():
        return [
            StarterOut(
                kind=view.item.kind,
                category=view.item.category,
                name=view.item.name,
                is_fixed=view.item.is_fixed,
                has_category=view.has_category,
                owned=view.owned,
                help=subcategory_help(view.item.kind, view.item.category, view.item.name),
            )
            for view in starter.list_starters(fin)
        ]


@router.post("/starter")
def create_starters(body: StarterIn, fin: Fin, today: Today) -> StarterDone:
    with finance_errors():
        created = starter.create_starters(
            fin, [(item.kind, item.category, item.name) for item in body.items]
        )
        return StarterDone(
            created=created, filled=starter.fill_history(fin, today) if body.fill else 0
        )


@router.put("/categories/{category_id}/nature", status_code=_NO_CONTENT)
def set_nature(category_id: uuid.UUID, body: NatureIn, fin: Fin) -> Response:
    with finance_errors():
        subcategories.set_nature(fin, category_id, body.nature)
    return Response(status_code=_NO_CONTENT)
