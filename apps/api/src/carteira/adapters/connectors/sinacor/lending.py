"""Nota de empréstimo (aluguel) de ativos, layout da Rico e da XP, a partir do **texto** do
PDF com o desenho da página (uma página por `\\f`).

Cada folha tem o cabeçalho (liquidação e número da nota), um bloco por contrato começando
em "Lado:" e o resumo financeiro. A folha é recusada inteira se algum campo de um contrato
não puder ser lido. Quando o resumo não bate com a soma dos contratos, a leitura segue e
sai um aviso para a pessoa conferir. Mensagens nunca repetem trechos do arquivo.
"""

import re
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal

from carteira.adapters.connectors.base import ParseError

MAX_CHARS = 2_000_000
MAX_PAGES = 200
MAX_CONTRACTS = 500
_ZERO = Decimal("0.00")
_TITLE = "NOTA DE EMPRÉSTIMO"
_MONEY = r"(-?\d{1,3}(?:\.\d{3}){0,4},\d{2})"
_DATE = r"(\d{2}/\d{2}/\d{4})"
_QUANTITY = r"(\d{1,3}(?:\.\d{3}){1,3}|\d{1,12})"
_HEADER = re.compile(rf"^{_DATE} - \d{{2}}:\d{{2}} {_DATE} (\d{{1,15}})(?: \d{{1,4}})?$", re.M)
_FIELDS = {
    "side": r"Lado: (Doador|Tomador)\b",
    "opened_on": rf"Abertura: {_DATE}",
    "settlement_value": rf"Valor Liquidação: {_MONEY}",
    "contract": r"Contrato: (\d{1,30}(?:-\d{1,4})?)",
    "due_on": rf"Vencimento: {_DATE}",
    "gross": rf"Remuneração: {_MONEY}",
    "rate": r"Taxa: (\d{1,4},\d{1,6}) ?%",
    "open": rf"Qtd\. Atual: {_QUANTITY}",
    "emoluments": rf"Emolumento: {_MONEY}",
    "ticker": r"Papel: ([A-Z][A-Z0-9]{3}\d{1,2})F?\b",
    "original": rf"Qtd\. Original: {_QUANTITY}",
    "withheld": rf"I\.R\.R\.F\.?: {_MONEY}",
    "settled": rf"Qtd\. Liquidação: {_QUANTITY}",
    "execution": rf"Corret\. Execução: {_MONEY}",
    "contract_value": rf"Valor do Contrato: {_MONEY}",
    "broker_tax": rf"IR s/ Corret\.: {_MONEY}",
    "clearing": rf"Corret\. Clearing: {_MONEY}",
    "net": rf"(?m:^Valor líquido {_MONEY}$)",
}
_PATTERNS = {name: re.compile(pattern) for name, pattern in _FIELDS.items()}
_SUMMARY = "Resumo Financeiro"


class _SheetError(ValueError):
    """Motivo, em pt-BR, para recusar uma folha."""


@dataclass(frozen=True, slots=True)
class LendingSettlement:
    note_number: str
    contract: str  # usado só para a chave; não é guardado
    lender: bool
    ticker: str
    opened_on: date
    due_on: date
    settled_on: date
    rate: Decimal
    original: int
    settled: int
    open: int
    contract_value: Decimal
    settlement_value: Decimal
    gross: Decimal
    emoluments: Decimal
    withheld: Decimal
    execution: Decimal
    clearing: Decimal
    broker_tax: Decimal
    net: Decimal


@dataclass(slots=True)
class LendingResult:
    settlements: list[LendingSettlement] = field(default_factory=list)
    errors: list[ParseError] = field(default_factory=list)  # `line` = folha
    warnings: list[ParseError] = field(default_factory=list)


def _number(text: str) -> Decimal:
    return Decimal(text.replace(".", "").replace(",", "."))


def _date(text: str) -> date:
    try:
        return datetime.strptime(text, "%d/%m/%Y").date()  # noqa: DTZ007 - só a data
    except ValueError:
        raise _SheetError("data inválida.") from None


def _contract(block: str, number: str, settled_on: date) -> LendingSettlement:
    found: dict[str, str] = {}
    for name, pattern in _PATTERNS.items():
        match = pattern.search(block)
        if match is None:
            raise _SheetError("um contrato tem campo faltando ou em formato desconhecido.")
        found[name] = match[1]
    return LendingSettlement(
        note_number=number,
        contract=found["contract"],
        lender=found["side"] == "Doador",
        ticker=found["ticker"],
        opened_on=_date(found["opened_on"]),
        due_on=_date(found["due_on"]),
        settled_on=settled_on,
        rate=_number(found["rate"]),
        original=int(_number(found["original"])),
        settled=int(_number(found["settled"])),
        open=int(_number(found["open"])),
        contract_value=_number(found["contract_value"]),
        settlement_value=_number(found["settlement_value"]),
        gross=_number(found["gross"]),
        emoluments=_number(found["emoluments"]),
        withheld=_number(found["withheld"]),
        execution=_number(found["execution"]),
        clearing=_number(found["clearing"]),
        broker_tax=_number(found["broker_tax"]),
        net=_number(found["net"]),
    )


def _summary_matches(summary: str, contracts: list[LendingSettlement]) -> bool:
    gross = re.search(rf"Valor Bruto {_MONEY}", summary)
    net = re.search(rf"(?m:^Valor líquido {_MONEY}$)", summary)
    if gross is None or net is None:
        return False
    return _number(gross[1]) == sum((c.gross for c in contracts), _ZERO) and _number(net[1]) == sum(
        (c.net for c in contracts), _ZERO
    )


def _sheet(text: str) -> tuple[list[LendingSettlement], bool]:
    if _TITLE not in text:
        raise _SheetError("folha não reconhecida como nota de empréstimo.")
    header = _HEADER.search(text)
    if header is None:
        raise _SheetError("não deu para ler a data de liquidação e o número da nota.")
    number, settled_on = header[3], _date(header[2])
    body, found_summary, summary = text.partition(_SUMMARY)
    blocks = body.split("Lado:")[1:]
    if not blocks:
        raise _SheetError("nenhum contrato na folha.")
    if len(blocks) > MAX_CONTRACTS:
        raise _SheetError("contratos demais numa folha.")
    contracts = [_contract(f"Lado:{block}", number, settled_on) for block in blocks]
    return contracts, bool(found_summary) and _summary_matches(summary, contracts)


def parse_lending(text: str) -> LendingResult:
    result = LendingResult()
    if len(text) > MAX_CHARS:
        result.errors.append(ParseError(1, "arquivo grande demais."))
        return result
    pages = text.split("\f")
    if len(pages) > MAX_PAGES:
        result.errors.append(ParseError(1, "folhas demais."))
        return result
    for index, page in enumerate(pages, start=1):
        # Um espaço só entre as palavras: as expressões não retrocedem em linha forjada.
        flat = "\n".join(" ".join(line.split()) for line in page.splitlines() if line.strip())
        if not flat:
            continue
        try:
            contracts, matches = _sheet(flat)
        except _SheetError as problem:
            result.errors.append(ParseError(index, str(problem)))
            continue
        if len(result.settlements) + len(contracts) > MAX_CONTRACTS:
            result.errors.append(ParseError(index, "contratos demais no arquivo."))
            break
        result.settlements.extend(contracts)
        if not matches:
            result.warnings.append(
                ParseError(index, "o resumo da nota não bate com a soma dos contratos. Confira.")
            )
    return result
