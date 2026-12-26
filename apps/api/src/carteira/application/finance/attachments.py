"""Comprovantes anexados aos lançamentos de Finanças (PDF ou imagem).

- O tipo vem dos primeiros bytes (`domain/finance/attachments.py`); o nome do arquivo
  enviado não é guardado nem usado em caminho algum: o arquivo vive cifrado no banco.
- O conteúdo é cifrado com a chave da pessoa (AES-256-GCM, contexto
  `finance_attachments.content:<pessoa>`), como as descrições.
- Só a dona lê: todo acesso filtra por `user_id`; lançamento ou anexo alheio = não achou.
- Apagar o lançamento apaga os anexos (cascata no banco); a exportação LGPD lista os
  anexos (sem o conteúdo).
- A regra de dedução no IRPF não está aqui: depende de fonte fiscal (M4).
"""

import uuid
from dataclasses import dataclass
from datetime import datetime

from carteira.adapters.persistence.models import FinanceAttachmentRow
from carteira.application.finance.context import Finance, FinanceNotFoundError
from carteira.domain.errors import DomainError
from carteira.domain.finance.attachments import (
    MAX_ATTACHMENT_BYTES,
    MAX_PER_TRANSACTION,
    MAX_PER_USER,
    AttachmentKind,
    detect_kind,
)

CONTENT = "finance_attachments.content"
_NOT_FOUND = "Comprovante não encontrado."


class InvalidAttachmentError(DomainError):
    """Arquivo vazio, grande demais, de tipo não aceito ou anexos demais."""


class AttachmentTooLargeError(InvalidAttachmentError):
    """Maior que o teto (a rota responde 413)."""


@dataclass(frozen=True, slots=True)
class AttachmentView:
    id: uuid.UUID
    transaction_id: uuid.UUID
    kind: AttachmentKind
    size_bytes: int
    created_at: datetime

    @property
    def file_name(self) -> str:
        """Nome do download, montado aqui (nunca o enviado): `comprovante-<id8>.<ext>`."""
        return f"comprovante-{str(self.id)[:8]}.{self.kind.extension}"


@dataclass(frozen=True, slots=True)
class AttachmentFile:
    view: AttachmentView
    content: bytes


def _view(row: FinanceAttachmentRow) -> AttachmentView:
    return AttachmentView(
        id=row.id,
        transaction_id=row.transaction_id,
        kind=AttachmentKind(row.kind),
        size_bytes=row.size_bytes,
        created_at=row.created_at,
    )


def _require_transaction(fin: Finance, transaction_id: uuid.UUID) -> None:
    if fin.repo.transaction(fin.user_id, transaction_id) is None:
        raise FinanceNotFoundError("Lançamento não encontrado.")


def file_kind(content: bytes) -> AttachmentKind:
    """O tipo do arquivo pelos bytes; vazio, grande demais ou de outro tipo é recusado."""
    if len(content) > MAX_ATTACHMENT_BYTES:
        raise AttachmentTooLargeError("O comprovante passa de 2 MB.")
    if not content:
        raise InvalidAttachmentError("O arquivo está vazio.")
    kind = detect_kind(content)
    if kind is None:
        raise InvalidAttachmentError("Envie um PDF ou uma imagem (JPG, PNG ou WebP).")
    return kind


def add_attachment(fin: Finance, transaction_id: uuid.UUID, content: bytes) -> AttachmentView:
    if len(content) > MAX_ATTACHMENT_BYTES:
        raise AttachmentTooLargeError("O comprovante passa de 2 MB.")
    fin.repo.lock_user(fin.user_id)  # os tetos não passam por corrida
    _require_transaction(fin, transaction_id)
    kind = file_kind(content)
    if fin.repo.count_attachments(fin.user_id, transaction_id) >= MAX_PER_TRANSACTION:
        raise InvalidAttachmentError(
            f"Cada lançamento pode ter até {MAX_PER_TRANSACTION} comprovantes."
        )
    if fin.repo.count_attachments(fin.user_id) >= MAX_PER_USER:
        raise InvalidAttachmentError(f"Você pode guardar até {MAX_PER_USER} comprovantes.")
    sealed = fin.seal_bytes(CONTENT, content)
    row = fin.repo.add_attachment(
        fin.user_id, transaction_id, kind=kind.value, size_bytes=len(content), content=sealed
    )
    fin.audit.record(fin.user_id, "finance.attachment_added", f"comprovante {kind.value}")
    return _view(row)


def list_attachments(fin: Finance, transaction_id: uuid.UUID) -> list[AttachmentView]:
    _require_transaction(fin, transaction_id)
    return [_view(row) for row in fin.repo.attachments(fin.user_id, transaction_id)]


def all_attachments(fin: Finance) -> list[AttachmentView]:
    """Todos os da pessoa, sem o conteúdo (exportação LGPD)."""
    return [_view(row) for row in fin.repo.attachments(fin.user_id)]


def read_attachment(fin: Finance, attachment_id: uuid.UUID) -> AttachmentFile:
    row = fin.repo.attachment(fin.user_id, attachment_id, with_content=True)
    if row is None:
        raise FinanceNotFoundError(_NOT_FOUND)
    return AttachmentFile(_view(row), fin.open_bytes(CONTENT, row.content))


def delete_attachment(fin: Finance, attachment_id: uuid.UUID) -> None:
    if not fin.repo.delete_attachment(fin.user_id, attachment_id):
        raise FinanceNotFoundError(_NOT_FOUND)
    fin.audit.record(fin.user_id, "finance.attachment_deleted", "comprovante")
