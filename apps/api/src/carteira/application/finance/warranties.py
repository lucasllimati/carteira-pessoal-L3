"""Garantias e notas (ideia H12): o que a pessoa comprou, até quando a garantia vale e a nota.

O nome e o arquivo ficam cifrados, com as regras dos comprovantes (`attachments.py`): tipo
pelos bytes, até 2 MB, nome do arquivo enviado nunca guardado. O prazo é o que a pessoa
informa: o app não calcula a garantia legal.
"""

import uuid
from dataclasses import dataclass
from datetime import date

from carteira.adapters.persistence.models import FinanceWarrantyRow
from carteira.application.finance.accounts import InvalidFinanceInputError
from carteira.application.finance.attachments import file_kind
from carteira.application.finance.context import Finance, FinanceNotFoundError
from carteira.application.limits import require_room
from carteira.domain.finance.attachments import AttachmentKind

NAME = "finance_warranties.name"
CONTENT = "finance_warranties.content"
MAX_WARRANTIES = 200
MAX_NAME = 80


@dataclass(frozen=True, slots=True)
class WarrantyInput:
    name: str
    bought_on: date
    ends_on: date


@dataclass(frozen=True, slots=True)
class WarrantyView:
    id: uuid.UUID
    data: WarrantyInput
    kind: AttachmentKind | None
    size_bytes: int | None

    @property
    def file_name(self) -> str | None:
        return self.kind and f"garantia-{str(self.id)[:8]}.{self.kind.extension}"


def _view(fin: Finance, row: FinanceWarrantyRow) -> WarrantyView:
    data = WarrantyInput(fin.open(NAME, row.name), row.bought_on, row.ends_on)
    kind = AttachmentKind(row.kind) if row.kind else None
    return WarrantyView(row.id, data, kind, row.size_bytes)


def _validate(data: WarrantyInput, today: date) -> str:
    name = data.name.strip()
    if not 1 <= len(name) <= MAX_NAME:
        raise InvalidFinanceInputError(f"Garantia: dê um nome de até {MAX_NAME} caracteres.")
    if data.bought_on > today:
        raise InvalidFinanceInputError("Garantia: a compra não pode estar no futuro.")
    if data.ends_on < data.bought_on:
        raise InvalidFinanceInputError("Garantia: ela não pode acabar antes da compra.")
    return name


def _row(fin: Finance, warranty_id: uuid.UUID, *, with_content: bool = False) -> FinanceWarrantyRow:
    row = fin.repo.warranty(fin.user_id, warranty_id, with_content=with_content)
    if row is None:
        raise FinanceNotFoundError("Garantia não encontrada.")
    return row


def list_warranties(fin: Finance) -> list[WarrantyView]:
    """A que acaba primeiro em cima."""
    return [_view(fin, row) for row in fin.repo.warranties(fin.user_id)]


def create_warranty(fin: Finance, data: WarrantyInput, today: date) -> WarrantyView:
    fin.repo.lock_user(fin.user_id)  # pedidos em paralelo não passam do teto
    name = _validate(data, today)
    require_room(fin.repo.count_warranties(fin.user_id), 1, MAX_WARRANTIES)
    row = FinanceWarrantyRow(
        user_id=fin.user_id,
        name=fin.seal(NAME, name),
        bought_on=data.bought_on,
        ends_on=data.ends_on,
    )
    fin.repo.add_warranty(row)
    fin.audit.record(fin.user_id, "finance.warranty_created", "garantia")
    return _view(fin, row)


def update_warranty(
    fin: Finance, warranty_id: uuid.UUID, data: WarrantyInput, today: date
) -> WarrantyView:
    row = _row(fin, warranty_id)
    row.name = fin.seal(NAME, _validate(data, today))
    row.bought_on, row.ends_on = data.bought_on, data.ends_on
    fin.audit.record(fin.user_id, "finance.warranty_updated", "garantia")
    return _view(fin, row)


def set_file(fin: Finance, warranty_id: uuid.UUID, content: bytes) -> WarrantyView:
    """Guarda a nota; a anterior, se houver, é trocada."""
    row = _row(fin, warranty_id)
    kind = file_kind(content)
    sealed = fin.seal_bytes(CONTENT, content)  # antes: cifrar consulta o banco
    row.kind, row.size_bytes, row.content = kind.value, len(content), sealed
    fin.audit.record(fin.user_id, "finance.warranty_file_set", f"nota {kind.value}")
    return _view(fin, row)


def read_file(fin: Finance, warranty_id: uuid.UUID) -> tuple[WarrantyView, bytes]:
    row = _row(fin, warranty_id, with_content=True)
    if row.content is None:
        raise FinanceNotFoundError("Esta garantia não tem nota guardada.")
    return _view(fin, row), fin.open_bytes(CONTENT, row.content)


def delete_warranty(fin: Finance, warranty_id: uuid.UUID) -> None:
    fin.repo.delete_warranty(_row(fin, warranty_id))
    fin.audit.record(fin.user_id, "finance.warranty_deleted", "garantia")
