"""Regras em lote e regras que envelheceram, sempre da pessoa da sessão.

- `POST /finance/rules/table/preview`: o que a tabela colada criaria, sem gravar.
- `POST /finance/rules/table`: cria as regras e aplica uma vez só.
- `GET /finance/rules/differences`: onde a escolha da pessoa difere da regra.

Texto da tabela só no corpo (vai cifrado para o banco e nunca para a URL). Limite de alterações
pesadas de `/finance/rules`. Anti-CSRF no roteador inteiro.
"""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field

from carteira.api.deps import Today, require_web_client
from carteira.api.routes.finance import (
    Fin,
    Gate,
    RuleOut,
    finance_errors,
    finance_slot,
    rule_out,
)
from carteira.application.finance import rule_differences, rule_table

router = APIRouter(prefix="/finance", tags=["finanças"], dependencies=[Depends(require_web_client)])

MAX_TABLE = 100_000


class TableIn(BaseModel):
    text: Annotated[str, Field(min_length=1, max_length=MAX_TABLE)]


class TableCreateIn(TableIn):
    create_categories: bool = False


class TableLineOut(BaseModel):
    line: int
    pattern: str
    category: str
    subcategory: str
    title: str
    tag: str
    status: rule_table.Status
    message: str


class TablePreviewOut(BaseModel):
    lines: list[TableLineOut]
    new_categories: list[str]
    changed: int


class TableOut(BaseModel):
    created: int
    recategorized: int


class DifferenceOut(BaseModel):
    rule: RuleOut
    category_id: uuid.UUID
    times: int


@router.post("/rules/table/preview")
def preview_table(body: TableIn, fin: Fin, gate: Gate) -> TablePreviewOut:
    with finance_slot(gate, fin.user_id), finance_errors():
        found = rule_table.preview_table(fin, body.text)
    return TablePreviewOut(
        lines=[
            TableLineOut(
                line=item.line.number,
                pattern=item.line.pattern,
                category=item.line.category,
                subcategory=item.line.subcategory,
                title=item.line.title,
                tag=item.line.tag,
                status=item.status,
                message=item.message,
            )
            for item in found.lines
        ],
        new_categories=found.new_categories,
        changed=found.changed,
    )


@router.post("/rules/table", status_code=status.HTTP_201_CREATED)
def create_table(body: TableCreateIn, fin: Fin, gate: Gate) -> TableOut:
    with finance_slot(gate, fin.user_id), finance_errors():
        made = rule_table.create_table(fin, body.text, create_categories=body.create_categories)
    return TableOut(created=made.created, recategorized=made.recategorized)


@router.get("/rules/differences")
def differences(fin: Fin, today: Today, gate: Gate) -> list[DifferenceOut]:
    with finance_slot(gate, fin.user_id), finance_errors():
        return [
            DifferenceOut(rule=rule_out(d.rule), category_id=d.category_id, times=d.times)
            for d in rule_differences.differences(fin, today)
        ]
