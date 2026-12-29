"""Pessoas com quem se divide, sempre da pessoa da sessão.

- `GET /finance/people`: o extrato de cada uma (gastou, pagou, falta e crédito).
- `GET`/`POST /finance/split-rules`, `PUT`/`DELETE /finance/split-rules/{id}`: a divisão de
  sempre de uma loja ou de um cartão.
- `GET`/`POST /finance/split-rules/{id}/existing`: quantos gastos já lançados ela dividiria desde
  um dia, e dividir.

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
    CreatedOut,
    Fin,
    Gate,
    TransactionOut,
    finance_errors,
    finance_slot,
    transaction_out,
)
from carteira.application.finance import people as people_cases
from carteira.application.finance import splits
from carteira.application.finance.receivables import MAX_WHO

router = APIRouter(prefix="/finance", tags=["finanças"], dependencies=[Depends(require_web_client)])

Since = Annotated[date, Query(ge=date(2000, 1, 1), le=date(2099, 12, 31))]


class PersonLineOut(BaseModel):
    on: date
    kind: Literal["spent", "paid"]
    amount: str
    entry: TransactionOut | None  # nulo: avulso sem lançamento
    note: str | None


class PersonOut(BaseModel):
    who: str
    spent: str
    paid: str
    owed: str  # gastou menos pagou
    credit: str  # adiantou e ainda não foi usado
    lines: list[PersonLineOut]


class PeopleOut(BaseModel):
    people: list[PersonOut]
    other_currency: int  # gastos em outra moeda, fora das somas


class SplitRuleIn(BaseModel):
    who: str = Field(min_length=1, max_length=MAX_WHO)
    pattern: Annotated[str, Field(max_length=200)] | None = None
    account_id: uuid.UUID | None = None
    own_pct: Annotated[Decimal, Field(ge=0, lt=100, max_digits=5, decimal_places=2)]

    def to_draft(self) -> splits.SplitDraft:
        return splits.SplitDraft(self.who, self.pattern, self.account_id, self.own_pct)


class SplitRuleOut(BaseModel):
    id: uuid.UUID
    who: str
    pattern: str | None
    account_id: uuid.UUID | None
    own_pct: str


class SplitCountOut(BaseModel):
    count: int


@router.get("/people")
def list_people(fin: Fin, gate: Gate, today: Today) -> PeopleOut:
    with finance_slot(gate, fin.user_id), finance_errors():
        found = people_cases.people(fin, today)
    result = []
    for one in found.people:
        spent, paid = one.total("spent"), one.total("paid")
        result.append(
            PersonOut(
                who=one.who,
                spent=f"{spent:.2f}",
                paid=f"{paid:.2f}",
                owed=f"{spent - paid:.2f}",
                credit=f"{one.credit:.2f}",
                lines=[
                    PersonLineOut(
                        on=line.on,
                        kind=line.kind,
                        amount=f"{line.amount:.2f}",
                        entry=transaction_out(line.entry) if line.entry else None,
                        note=line.note,
                    )
                    for line in one.lines
                ],
            )
        )
    return PeopleOut(people=result, other_currency=found.other_currency)


@router.get("/split-rules")
def list_split_rules(fin: Fin) -> list[SplitRuleOut]:
    with finance_errors():
        return [
            SplitRuleOut(
                id=rule.id,
                who=rule.who,
                pattern=rule.pattern,
                account_id=rule.account_id,
                own_pct=f"{rule.own_pct:.2f}",
            )
            for rule in splits.list_rules(fin)
        ]


@router.post("/split-rules", status_code=status.HTTP_201_CREATED)
def create_split_rule(body: SplitRuleIn, fin: Fin) -> CreatedOut:
    with finance_errors():
        return CreatedOut(id=splits.create_rule(fin, body.to_draft()))


@router.put("/split-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def update_split_rule(rule_id: uuid.UUID, body: SplitRuleIn, fin: Fin) -> Response:
    with finance_errors():
        splits.update_rule(fin, rule_id, body.to_draft())
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("/split-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_split_rule(rule_id: uuid.UUID, fin: Fin) -> Response:
    with finance_errors():
        splits.delete_rule(fin, rule_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/split-rules/{rule_id}/existing")
def count_existing(rule_id: uuid.UUID, fin: Fin, gate: Gate, since: Since) -> SplitCountOut:
    with finance_slot(gate, fin.user_id), finance_errors():
        return SplitCountOut(count=splits.count_existing(fin, rule_id, since))


@router.post("/split-rules/{rule_id}/existing")
def split_existing(rule_id: uuid.UUID, fin: Fin, gate: Gate, since: Since) -> SplitCountOut:
    with finance_slot(gate, fin.user_id), finance_errors():
        return SplitCountOut(count=splits.apply(fin, rule_id, since))
