"""Notas de aluguel (empréstimo) em PDF: ler, gravar sem repetir, resumir e apagar.

O PDF não é guardado nem o número do contrato: só o que a tela mostra e chaves em hash.
Nada aqui mexe nos lançamentos, na posição ou no imposto.
"""

import hashlib
import time
import uuid
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from carteira.adapters.connectors.sinacor.lending import (
    LendingResult,
    LendingSettlement,
    parse_lending,
)
from carteira.adapters.connectors.sinacor.pdf import TIMEOUT_SECONDS, extract_text
from carteira.adapters.persistence.models import LendingSettlementRow
from carteira.adapters.persistence.repositories import LendingRepository
from carteira.application.brokerage_notes import (
    BATCH_SECONDS,
    batch_late,
    blamed,
    file_timeout,
)
from carteira.application.imports import Repositories, safe_file_name
from carteira.application.limits import require_room
from carteira.core import plural
from carteira.domain.errors import DomainError
from carteira.domain.lending import LendingRecord, YearTotal, open_contracts, yearly_totals

MAX_SETTLEMENTS_PER_USER = 5000


class EmptyLendingError(DomainError):
    """O PDF foi lido, mas não deu nenhum contrato."""


class LendingNotFoundError(DomainError):
    """Liquidação de aluguel inexistente (ou de outra pessoa)."""


@dataclass(frozen=True, slots=True)
class FileRead:
    result: LendingResult | None
    problem: DomainError | None = None


@dataclass(frozen=True, slots=True)
class LendingFile:
    name: str
    sha256: str
    result: LendingResult


@dataclass(frozen=True, slots=True)
class Saved:
    saved: int
    repeated: int


@dataclass(frozen=True, slots=True)
class Overview:
    rows: Sequence[LendingSettlementRow]
    open: list[LendingSettlementRow]
    years: list[YearTotal]


def read_note(content: bytes, password: str, *, timeout: float = TIMEOUT_SECONDS) -> LendingResult:
    result = parse_lending(extract_text(content, password, timeout=timeout))
    if not result.settlements:
        reason = result.errors[0].message if result.errors else "o arquivo não tem contratos."
        raise EmptyLendingError(f"Nenhum contrato de aluguel foi lido: {reason}")
    return result


def read_files(
    contents: Sequence[bytes], password: str, *, clock: Callable[[], float] = time.monotonic
) -> list[FileRead]:
    """Um PDF por vez, com o mesmo prazo do envio das notas de negociação."""
    several = len(contents) > 1
    started = clock()
    found: list[FileRead] = []
    for content in contents:
        timeout = file_timeout(BATCH_SECONDS - (clock() - started), several=several)
        if timeout is None:
            found.append(FileRead(None, batch_late()))
            continue
        try:
            found.append(FileRead(read_note(content, password, timeout=timeout)))
        except DomainError as exc:
            found.append(FileRead(None, blamed(exc, timeout)))
    return found


def save_notes(
    repos: Repositories,
    lending: LendingRepository,
    user_id: uuid.UUID,
    files: Sequence[LendingFile],
) -> Saved:
    repos.ledger.lock_user(user_id)
    rows = _rows(user_id, files)
    known = lending.known_keys(user_id, [row.dedupe_key for row in rows])
    new = [row for row in rows if row.dedupe_key not in known]
    # Só as novas contam no teto: reenviar o que já está gravado nunca é recusado.
    require_room(lending.count(user_id), len(new), MAX_SETTLEMENTS_PER_USER)
    lending.add(new)
    repos.audit.record(
        user_id, "lending_note.imported", f"{plural.count(len(new), 'contrato')} de aluguel"
    )
    return Saved(len(new), len(rows) - len(new))


def records(lending: LendingRepository, user_id: uuid.UUID) -> list[LendingRecord]:
    """As liquidações da carteira do repositório, como o domínio as lê."""
    return [_record(row) for row in lending.list_rows(user_id)]


def overview(lending: LendingRepository, user_id: uuid.UUID) -> Overview:
    rows = lending.list_rows(user_id)
    records = [_record(row) for row in rows]
    by_record = {id(record): row for record, row in zip(records, rows, strict=True)}
    return Overview(
        rows, [by_record[id(r)] for r in open_contracts(records)], yearly_totals(records)
    )


def delete_settlement(
    repos: Repositories, lending: LendingRepository, user_id: uuid.UUID, row_id: uuid.UUID
) -> None:
    repos.ledger.lock_user(user_id)
    if not lending.delete(user_id, row_id):
        raise LendingNotFoundError("Contrato não encontrado.")
    repos.audit.record(user_id, "lending_note.deleted", "1 contrato de aluguel")


def delete_note(
    repos: Repositories, lending: LendingRepository, user_id: uuid.UUID, note_number: str
) -> int:
    """Apaga de uma vez todos os contratos de uma nota (a pessoa errou o arquivo)."""
    repos.ledger.lock_user(user_id)
    removed = lending.delete_note(user_id, note_number)
    if removed == 0:
        raise LendingNotFoundError("Nota não encontrada.")
    repos.audit.record(
        user_id, "lending_note.deleted", f"{plural.count(removed, 'contrato')} de aluguel"
    )
    return removed


def _rows(user_id: uuid.UUID, files: Sequence[LendingFile]) -> list[LendingSettlementRow]:
    """Uma linha por chave: a mesma nota em dois arquivos do envio entra uma vez só."""
    found: dict[str, LendingSettlementRow] = {}
    for file in files:
        # Duas liquidações idênticas na mesma nota são duas: a ordem entra na chave.
        seen: Counter[str] = Counter()
        for item in file.result.settlements:
            natural = _natural(item)
            seen[natural] += 1
            key = _hash(natural, seen[natural])
            found.setdefault(key, _row(user_id, item, key, file))
    return list(found.values())


def _hash(*parts: object) -> str:
    return hashlib.sha256("\x1f".join(str(p) for p in parts).encode()).hexdigest()


def _contract_ref(item: LendingSettlement) -> str:
    return _hash("contract", item.lender, item.contract)


def _natural(item: LendingSettlement) -> str:
    return _hash(
        item.note_number,
        _contract_ref(item),
        item.settled_on.isoformat(),
        item.settled,
        item.open,
        item.gross,
        item.net,
    )


def _row(
    user_id: uuid.UUID, item: LendingSettlement, key: str, file: LendingFile
) -> LendingSettlementRow:
    return LendingSettlementRow(
        user_id=user_id,
        note_number=item.note_number,
        contract_ref=_contract_ref(item),
        dedupe_key=key,
        lender=item.lender,
        ticker=item.ticker,
        opened_on=item.opened_on,
        due_on=item.due_on,
        settled_on=item.settled_on,
        rate=item.rate,
        quantity_original=item.original,
        quantity_settled=item.settled,
        quantity_open=item.open,
        contract_value=item.contract_value,
        settlement_value=item.settlement_value,
        gross=item.gross,
        emoluments=item.emoluments,
        withheld=item.withheld,
        execution=item.execution,
        clearing=item.clearing,
        broker_tax=item.broker_tax,
        net=item.net,
        file_name=safe_file_name(file.name),
        file_sha256=file.sha256,
    )


def _record(row: LendingSettlementRow) -> LendingRecord:
    return LendingRecord(
        ref=row.contract_ref,
        lender=row.lender,
        ticker=row.ticker,
        due_on=row.due_on,
        settled_on=row.settled_on,
        rate=row.rate,
        open=row.quantity_open,
        gross=row.gross,
        withheld=row.withheld,
        net=row.net,
    )
