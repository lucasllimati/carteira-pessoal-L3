"""Pasta de comprovantes do ano: os gastos com saúde, educação e previdência, e o que falta anexar.

Só junta o que a pessoa já lançou: entram as categorias com esses nomes e o que tiver a etiqueta
"irpf". **Não diz o que é dedutível**: isso depende da lei do ano e de cada caso.
O zip leva os comprovantes decifrados e uma lista em CSV, montado na memória, sem arquivo no disco.
"""

import csv
import io
import uuid
import zipfile
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from typing import Final

from carteira.application.finance.attachments import (
    AttachmentView,
    InvalidAttachmentError,
    all_attachments,
    read_attachment,
)
from carteira.application.finance.context import Finance
from carteira.application.finance.transactions import TransactionView, currencies, view
from carteira.domain.finance.text import normalize

TAG: Final = "irpf"
MAX_ZIP_BYTES: Final = 60 * 1024 * 1024
_NAMES = ("SAUDE", "EDUCACAO", "PREVIDENCIA")
_TAGGED = "Etiqueta irpf"


@dataclass(frozen=True, slots=True)
class FolderEntry:
    entry: TransactionView
    receipts: list[AttachmentView]


@dataclass(frozen=True, slots=True)
class FolderGroup:
    name: str
    entries: list[FolderEntry]


def irpf_folder(fin: Finance, year: int) -> list[FolderGroup]:
    """Por categoria, do mais antigo ao mais novo. A etiqueta vale para qualquer categoria."""
    wanted = {
        row.id: row.name
        for row in fin.repo.categories(fin.user_id)
        if normalize(row.name).startswith(_NAMES)
    }
    receipts: dict[uuid.UUID, list[AttachmentView]] = defaultdict(list)
    for one in all_attachments(fin):
        receipts[one.transaction_id].append(one)
    money = currencies(fin)
    groups: dict[str, list[FolderEntry]] = {}
    rows = fin.repo.transactions(fin.user_id, start=date(year, 1, 1), end=date(year, 12, 31))
    for row in sorted(rows, key=lambda r: (r.posted_on, str(r.id))):
        if row.amount > 0 or row.transfer_id is not None:
            continue
        name = wanted.get(row.category_id) if row.category_id else None
        if name is None and TAG in {tag.casefold() for tag in row.tags or ()}:
            name = _TAGGED
        if name is not None:
            entry = FolderEntry(view(fin, row, money[row.account_id]), receipts[row.id])
            groups.setdefault(name, []).append(entry)
    return [FolderGroup(name, groups[name]) for name in sorted(groups)]


def _safe(text: str) -> str:
    """Texto que uma planilha não leia como fórmula."""
    return f"'{text}" if text[:1] in {"=", "+", "-", "@", "\t", "\r"} else text


def folder_zip(fin: Finance, groups: Sequence[FolderGroup]) -> bytes:
    size = sum(r.size_bytes for g in groups for one in g.entries for r in one.receipts)
    if size == 0:
        raise InvalidAttachmentError("Nenhum comprovante anexado neste ano.")
    if size > MAX_ZIP_BYTES:
        raise InvalidAttachmentError(
            "Os comprovantes do ano passam de 60 MB. Baixe-os pelos lançamentos."
        )
    listing = io.StringIO()
    table = csv.writer(listing, delimiter=";")
    table.writerow(["Grupo", "Data", "Descrição", "Moeda", "Valor", "Comprovantes"])
    packed = io.BytesIO()
    # PDF e foto já vêm comprimidos: só guarda.
    with zipfile.ZipFile(packed, "w", zipfile.ZIP_STORED) as target:
        for group in groups:
            for one in group.entries:
                names = []
                for receipt in one.receipts:
                    names.append(f"{one.entry.posted_on}-{receipt.file_name}")
                    target.writestr(names[-1], read_attachment(fin, receipt.id).content)
                amount = one.entry.amount
                table.writerow(
                    [
                        _safe(group.name),
                        one.entry.posted_on.strftime("%d/%m/%Y"),
                        _safe(one.entry.title or one.entry.description),
                        amount.currency.value,
                        f"{-amount.amount:.2f}".replace(".", ","),
                        ", ".join(names) or "falta",
                    ]
                )
        target.writestr("lista.csv", "\ufeff" + listing.getvalue())
    fin.audit.record(fin.user_id, "finance.irpf_folder", "comprovantes do ano baixados")
    return packed.getvalue()
