"""Leitor do Excel de Movimentação da Área do Investidor B3.

O extrato traz tudo que entrou e saiu da custódia. Cada linha vai para o seu destino
(regras em README.md; a leitura do arquivo real foi só estrutural):

- **Proventos:** crédito de Dividendo, Juros Sobre Capital Próprio e Rendimento
  (inclusive "- Transferido"), pelo Valor da Operação.
- **Reembolso** (crédito, com código e valor): o provento de ação alugada, repassado por quem
  a tomou. Entra como provento marcado; o tipo sai do rótulo ou, sem ele, fica "outro" e a
  importação o descobre pelo provento do mesmo ativo e dia.
- **Compras e vendas:** "Transferência - Liquidação" com preço (crédito = compra,
  débito = venda), na data de liquidação, sem custos (o extrato não os traz).
  - Débito **sem** preço = ações saindo para empréstimo (aluguel): continuam suas.
  - O crédito com preço que devolve esse empréstimo (mesmo ativo e quantidade, com
    linha "Empréstimo" da mesma quantidade até 3 dias antes) também não é compra.
  - A saída sem volta neste arquivo vai em `loans`: a central pergunta se a compra igual
    que vier depois, neste ou em outro arquivo, é a volta.
- **Eventos:** Desdobro (ações recebidas), Grupamento (nova quantidade; linhas do
  mesmo dia somadas), Bonificação em Ativos e Atualização (subscrição convertida),
  essas duas com custo pendente: o extrato não informa o custo.
- **Leilão de Fração:** venda da fração, na data do leilão ("Fração em Ativos" é
  informativa).
- **Renda fixa e Tesouro** (produto sem código de negociação): APLICAÇÃO, COMPRA /
  VENDA e Compra são aportes; VENCIMENTO, RESGATE ANTECIPADO e Resgate, resgates
  (sem valor no extrato, como os vencimentos, viram encerramento).
- **Direitos e recibos de subscrição** (finais 1, 2, 9, 10, 12 a 15; ADR 0030): viram
  `RightsMove`, fora do ledger: Direito de Subscrição (crédito), compra e venda com preço,
  Cessão de Direitos, Exercido, Não Exercido, Recibo de Subscrição (crédito) e
  Atualização (débito). O resto dessas linhas é contado como "Direitos e recibos de
  subscrição".
- **Corretora** (coluna "Instituição", opcional): vai nas compras e vendas, só para informar.
- **Ignorado e contado em `skipped`:** empréstimos, reembolsos sem código ou valor,
  transferências de custódia e o que não for reconhecido.

Mesmas defesas do leitor de Negociação (`xlsx.py`): zip inspecionado, `defusedxml`,
linhas e colunas limitadas e erro genérico de arquivo.
"""

import io
import re
from bisect import bisect_left
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from decimal import Decimal

from openpyxl import load_workbook

from carteira.adapters.connectors.base import (
    INSTITUTION_COLUMN,
    FixedIncomeMovement,
    ParseError,
    ParseResult,
    RowError,
    clean_cell_text,
    normalize_label,
    parse_date,
    parse_decimal,
    read_broker,
)
from carteira.adapters.connectors.xlsx import (
    INVALID_FILE,
    READ_ERRORS,
    is_safe_zip,
    reject_oversized,
    scan_rows,
)
from carteira.domain.errors import DomainError
from carteira.domain.holdings import HoldingEntry, HoldingEntryKind
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.ledger import CorporateEvent, CorporateEventKind, Trade, TradeSide
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass
from carteira.domain.portfolio.issues import LoanExit
from carteira.domain.portfolio.rights import RightsMove, RightsMoveKind

COLUMNS = {
    "direction": "Entrada/Saída",
    "date": "Data",
    "movement": "Movimentação",
    "product": "Produto",
    "quantity": "Quantidade",
    "value": "Valor da Operação",
}
PRICE_COLUMN = "Preço unitário"
MAX_ROWS = 50_000
_CREDIT = "credito"
# Prefixos (normalizados) das movimentações que são proventos.
_INCOME_PREFIXES = (
    ("juros sobre capital proprio", IncomeKind.JCP),
    ("dividendo", IncomeKind.DIVIDEND),
    ("rendimento", IncomeKind.FII_INCOME),
)
_REIMBURSEMENT = "reembolso"
# O que o rótulo do reembolso pode dizer do provento original.
_REIMBURSED_KINDS = (
    ("juros", IncomeKind.JCP),
    ("dividendo", IncomeKind.DIVIDEND),
    ("rendimento", IncomeKind.FII_INCOME),
)
_SETTLEMENT = "transferencia - liquidacao"
_LENDING = "emprestimo"
_FRACTION_AUCTION = "leilao de fracao"
_EVENTS = {
    "desdobro": CorporateEventKind.SPLIT,
    "grupamento": CorporateEventKind.REVERSE_SPLIT,
    "bonificacao em ativos": CorporateEventKind.BONUS,
    "atualizacao": CorporateEventKind.SUBSCRIPTION,
}
# Renda fixa: o sentido vem de Entrada/Saída (crédito = aporte, débito = resgate). Cada
# rótulo aceita só o sentido esperado; "COMPRA / VENDA" aceita os dois.
_DEPOSIT, _WITHDRAWAL = HoldingEntryKind.DEPOSIT, HoldingEntryKind.WITHDRAWAL
_FIXED_INCOME: dict[str, dict[bool, HoldingEntryKind]] = {
    "aplicacao": {True: _DEPOSIT},
    "compra": {True: _DEPOSIT},
    "compra / venda": {True: _DEPOSIT, False: _WITHDRAWAL},
    "vencimento": {False: _WITHDRAWAL},
    "resgate antecipado": {False: _WITHDRAWAL},
    "resgate": {False: _WITHDRAWAL},
}
_REVERSE_SPLIT_LABEL = "grupamento"
_B3_CODE = re.compile(r"[A-Z0-9]{4}([0-9]{1,2})")  # só dígitos ASCII
# Finais de direitos (1, 2; 12 nos FIIs) e recibos de subscrição (9, 10; 13 a 15).
_RIGHTS_SUFFIXES = frozenset({"1", "2", "9", "10", "12", "13", "14", "15"})
# Linhas de direito ou recibo que mexem na posição: (movimentação, é crédito) → tipo.
_RIGHTS_MOVES = {
    ("direito de subscricao", True): RightsMoveKind.RECEIVED,
    ("direitos de subscricao - exercido", False): RightsMoveKind.EXERCISED,
    ("direitos de subscricao - nao exercido", False): RightsMoveKind.LAPSED,
    ("cessao de direitos", False): RightsMoveKind.SOLD,
    ("recibo de subscricao", True): RightsMoveKind.RECEIPT,
    ("atualizacao", False): RightsMoveKind.CONVERTED,
}
_LENDING_WINDOW = timedelta(days=3)
_EMPTY = {"", "-"}
_CENT = Decimal("0.01")
_QUANTITY_PLACES = Decimal("1e-10")
_PRICE_PLACES = Decimal("1e-8")
_MAX_QUANTITY = Decimal(10) ** 12
RIGHTS_LABEL = "Direitos e recibos de subscrição"
LENDING_LABEL = "Ações emprestadas (saída e volta)"


@dataclass(frozen=True, slots=True)
class _Row:
    line: int
    credit: bool
    day: date
    movement: str  # normalizado
    label: str  # como no arquivo
    product: str
    ticker: str | None  # código B3 válido, ou None
    quantity: Decimal | None
    price: Decimal | None
    value: Decimal | None
    institution: str | None = None  # a corretora (coluna opcional)


def parse_b3_movimentacao(content: bytes) -> ParseResult:
    result = ParseResult()
    if not is_safe_zip(content):
        result.errors.append(ParseError(0, INVALID_FILE))
        return result
    try:
        rows = _read_workbook(content, result)
    except READ_ERRORS:
        # Falha no meio da leitura: descarta tudo para não gravar extrato parcial.
        result.clear()
        result.errors[:] = [ParseError(0, INVALID_FILE)]
        return result
    _interpret(rows, result)
    return result


def _read_workbook(content: bytes, result: ParseResult) -> list[_Row]:
    workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
    try:
        lines = scan_rows(workbook.worksheets[0])
        first = next(lines, ())
        reject_oversized(first)
        header = [normalize_label(str(cell or "")) for cell in first]
        missing = [label for label in COLUMNS.values() if normalize_label(label) not in header]
        if missing:
            result.errors.append(ParseError(1, f"Colunas da B3 ausentes: {', '.join(missing)}."))
            return []
        index = {key: header.index(normalize_label(label)) for key, label in COLUMNS.items()}
        for key, label in (("price", PRICE_COLUMN), ("institution", INSTITUTION_COLUMN)):
            if normalize_label(label) in header:  # colunas opcionais
                index[key] = header.index(normalize_label(label))
        rows: list[_Row] = []
        for line_number, row in enumerate(lines, start=2):
            reject_oversized(row)
            if not any(cell not in (None, "") for cell in row):
                continue
            if len(rows) >= MAX_ROWS:
                result.errors.append(
                    ParseError(
                        0,
                        f"Arquivo com mais de {MAX_ROWS} linhas; o restante foi ignorado. "
                        "Baixe da B3 em períodos menores e envie cada arquivo.",
                    )
                )
                break
            try:
                rows.append(_to_row(line_number, row, index))
            except (RowError, DomainError) as exc:
                result.errors.append(ParseError(line_number, str(exc)))
        return rows
    finally:
        workbook.close()


def _to_row(line: int, row: Sequence[object], index: dict[str, int]) -> _Row:
    def cell(key: str) -> object:
        position = index.get(key)
        return row[position] if position is not None and position < len(row) else None

    label = clean_cell_text(cell("movement"))
    product = clean_cell_text(cell("product"))
    code = product.split(" - ", 1)[0].strip().upper()
    return _Row(
        line=line,
        credit=normalize_label(str(cell("direction") or "")) == _CREDIT,
        day=parse_date(cell("date")),
        # A B3 escreve "Excercído" em parte das linhas (extratos de 2019 a 2024).
        movement=normalize_label(label).rstrip("/ ").replace("excercido", "exercido"),
        label=label[:60] or "Sem tipo",
        product=product,
        ticker=code if _B3_CODE.fullmatch(code) else None,
        quantity=_number(cell("quantity")),
        price=_number(cell("price")),
        value=_number(cell("value")),
        institution=read_broker(cell("institution")),
    )


def _number(raw: object) -> Decimal | None:
    if raw is None or str(raw).strip() in _EMPTY:
        return None
    return parse_decimal(raw, decimal_comma=True)


def _is_rights(ticker: str | None) -> bool:
    match = _B3_CODE.fullmatch(ticker or "")
    return match is not None and match.group(1) in _RIGHTS_SUFFIXES


def _interpret(rows: list[_Row], result: ParseResult) -> None:
    lending_returns, open_exits = _lending_returns(rows)
    result.loans.extend(open_exits)
    reverse_splits: dict[tuple[date, str], int] = {}
    broken_groups: set[tuple[date, str]] = set()
    for row in rows:
        try:
            _route(row, rows, lending_returns, reverse_splits, result)
        except (RowError, DomainError, ArithmeticError) as exc:
            message = str(exc) if not isinstance(exc, ArithmeticError) else "Número inválido."
            result.errors.append(ParseError(row.line, message))
            if row.movement == _REVERSE_SPLIT_LABEL and row.ticker is not None:
                broken_groups.add((row.day, row.ticker))
    if broken_groups:
        _drop_broken_reverse_splits(result, broken_groups)


def _drop_broken_reverse_splits(result: ParseResult, broken: set[tuple[date, str]]) -> None:
    """Grupamento é a soma das linhas do dia: com uma linha ruim, o total não vale."""
    events, lines = [], []
    for event, line in zip(result.events, result.event_lines, strict=True):
        if (
            event.kind is CorporateEventKind.REVERSE_SPLIT
            and (event.event_date, event.ticker) in broken
        ):
            result.errors.append(
                ParseError(line, "Grupamento descartado: outra linha do mesmo dia tem problema.")
            )
            continue
        events.append(event)
        lines.append(line)
    result.events[:] = events
    result.event_lines[:] = lines


def _route(
    row: _Row,
    rows: list[_Row],
    lending_returns: set[int],
    reverse_splits: dict[tuple[date, str], int],
    result: ParseResult,
) -> None:
    kind = _income_kind(row.movement)
    if kind is not None:
        if row.credit:
            result.income.append(_to_income(row, kind))
        return
    if row.movement.startswith(_REIMBURSEMENT) and row.credit and row.ticker and row.value:
        kind = next((k for word, k in _REIMBURSED_KINDS if word in row.movement), IncomeKind.OTHER)
        result.income.append(replace(_to_income(row, kind), reimbursement=True))
        return
    if _is_rights(row.ticker):
        _rights(row, result)
    elif row.movement == _SETTLEMENT and row.ticker is not None:
        _settlement(row, lending_returns, result)
    elif row.movement in _EVENTS and row.ticker is not None and row.credit:
        _event(row, _EVENTS[row.movement], reverse_splits, result)
    elif row.movement == _FRACTION_AUCTION and row.ticker is not None and row.credit:
        result.trades.append(_trade(row, TradeSide.SELL))
        result.trade_lines.append(row.line)
    elif row.movement in _FIXED_INCOME and row.ticker is None:
        direction = _FIXED_INCOME[row.movement].get(row.credit)
        if direction is None:
            raise RowError(
                f"{row.label} em {'crédito' if row.credit else 'débito'} não é esperado."
            )
        result.fixed_income.append(_fixed_income(row, direction))
    else:
        _skip(result, row.label)


def _rights(row: _Row, result: ParseResult) -> None:
    """Direito ou recibo: vira movimento da posição de direitos ou fica contado."""
    assert row.ticker is not None  # noqa: S101 - só chamado com código B3
    kind = _RIGHTS_MOVES.get((row.movement, row.credit))
    price: Money | None = None
    if row.price is not None and row.price < 0:
        raise RowError("Preço unitário negativo.")
    if row.movement == _SETTLEMENT and row.price:
        kind = RightsMoveKind.BOUGHT if row.credit else RightsMoveKind.SOLD
    if kind is None:
        _skip(result, RIGHTS_LABEL)
        return
    if row.price and kind in {RightsMoveKind.BOUGHT, RightsMoveKind.SOLD}:
        if row.price != row.price.quantize(_PRICE_PLACES):
            raise RowError("Preço com mais de 8 casas decimais.")
        price = Money(row.price, Currency.BRL)
    result.rights.append(RightsMove(row.day, row.ticker, kind, _quantity(row), price))


def _skip(result: ParseResult, label: str) -> None:
    result.skipped[label] = result.skipped.get(label, 0) + 1


type _LoanKey = tuple[str | None, Decimal | None]


def _lending_returns(rows: list[_Row]) -> tuple[set[int], list[LoanExit]]:
    """Linhas de crédito com preço que só devolvem ações emprestadas, e as saídas sem volta.

    Para cada saída sem preço (em ordem de data), o retorno é o primeiro crédito com
    preço do mesmo ativo e quantidade, na data da saída ou depois, que tenha uma linha
    "Empréstimo" da mesma quantidade até 3 dias antes. Índices por (ativo, quantidade)
    e busca binária: um arquivo montado para ser lento (tudo no mesmo ativo) continua
    rápido.
    """
    loan_days: defaultdict[_LoanKey, list[date]] = defaultdict(list)
    candidates: defaultdict[_LoanKey, list[_Row]] = defaultdict(list)
    for row in rows:
        key = (row.ticker, row.quantity)
        if row.movement == _LENDING:
            loan_days[key].append(row.day)
        elif row.movement == _SETTLEMENT and row.credit and row.price:
            candidates[key].append(row)
    for days in loan_days.values():
        days.sort()
    # Só os créditos com "Empréstimo" logo antes podem ser retorno.
    returnable: dict[_LoanKey, list[_Row]] = {}
    for key, settled in candidates.items():
        days = loan_days.get(key, [])
        returnable[key] = sorted(
            (c for c in settled if _loan_before(days, c.day)), key=lambda c: (c.day, c.line)
        )
    lent = sorted(
        (r for r in rows if r.movement == _SETTLEMENT and not r.credit and not r.price),
        key=lambda r: (r.day, r.line),
    )
    returns: set[int] = set()
    still_out: list[_Row] = []
    cursor: dict[_LoanKey, int] = {}
    for out in lent:
        key = (out.ticker, out.quantity)
        queue = returnable.get(key, [])
        position = cursor.get(key, 0)
        # Saídas em ordem de data: o que ficou para trás já foi usado ou é anterior.
        while position < len(queue) and queue[position].day < out.day:
            position += 1
        if position < len(queue):
            returns.add(queue[position].line)
            position += 1
        else:
            still_out.append(out)
        cursor[key] = position
    return returns, _open_exits(rows, still_out)


def _open_exits(rows: list[_Row], still_out: list[_Row]) -> list[LoanExit]:
    """As saídas que nem um crédito sem preço devolveu. Só ações e cotas com quantidade."""
    back: defaultdict[_LoanKey, list[date]] = defaultdict(list)
    for row in rows:
        if row.movement == _SETTLEMENT and row.credit and not row.price:
            back[row.ticker, row.quantity].append(row.day)
    for days in back.values():
        days.sort(reverse=True)  # a mais antiga sai do fim
    exits: list[LoanExit] = []
    for out in still_out:
        if out.ticker is None or _is_rights(out.ticker) or not _storable(out.quantity):
            continue
        days = back[out.ticker, out.quantity]
        while days and days[-1] < out.day:
            days.pop()
        if days:
            days.pop()
            continue
        assert out.quantity is not None  # noqa: S101 - conferido em `_storable`
        exits.append(LoanExit(out.day, out.ticker, out.quantity))
    return exits


def _storable(quantity: Decimal | None) -> bool:
    return (
        quantity is not None
        and 0 < quantity < _MAX_QUANTITY
        and (quantity == quantity.quantize(_QUANTITY_PLACES))
    )


def _loan_before(days: list[date], day: date) -> bool:
    """Há linha "Empréstimo" entre `day` - 3 dias e `day`?"""
    index = bisect_left(days, day - _LENDING_WINDOW)
    return index < len(days) and days[index] <= day


def _settlement(row: _Row, lending_returns: set[int], result: ParseResult) -> None:
    if not row.price or row.line in lending_returns:
        _skip(result, LENDING_LABEL)
        return
    result.trades.append(_trade(row, TradeSide.BUY if row.credit else TradeSide.SELL))
    result.trade_lines.append(row.line)


def _quantity(row: _Row) -> Decimal:
    if row.quantity is None or row.quantity <= 0:
        raise RowError("Quantidade ausente ou inválida.")
    if row.quantity != row.quantity.quantize(_QUANTITY_PLACES):
        raise RowError("Quantidade com mais de 10 casas decimais.")
    return row.quantity


def _trade(row: _Row, side: TradeSide) -> Trade:
    if row.price is None or row.price <= 0:
        raise RowError("Preço unitário ausente.")
    if row.price != row.price.quantize(_PRICE_PLACES):
        raise RowError("Preço com mais de 8 casas decimais.")
    assert row.ticker is not None  # noqa: S101 - só chamado com código B3
    return Trade(
        trade_date=row.day,
        ticker=row.ticker,
        side=side,
        quantity=_quantity(row),
        unit_price=Money(row.price, Currency.BRL),
        fees=Money.zero(Currency.BRL),
        institution=row.institution,
    )


def _event(
    row: _Row,
    kind: CorporateEventKind,
    reverse_splits: dict[tuple[date, str], int],
    result: ParseResult,
) -> None:
    assert row.ticker is not None  # noqa: S101 - só chamado com código B3
    quantity = _quantity(row)
    key = (row.day, row.ticker)
    if kind is CorporateEventKind.REVERSE_SPLIT and key in reverse_splits:
        # Mesmo grupamento em outra instituição: a nova quantidade total é a soma.
        position = reverse_splits[key]
        previous = result.events[position]
        quantity += previous.quantity
        result.events[position] = CorporateEvent(row.day, row.ticker, kind, quantity, Currency.BRL)
        return
    if kind is CorporateEventKind.REVERSE_SPLIT:
        reverse_splits[key] = len(result.events)
    result.events.append(CorporateEvent(row.day, row.ticker, kind, quantity, Currency.BRL))
    result.event_lines.append(row.line)


def _fixed_income(row: _Row, kind: HoldingEntryKind) -> FixedIncomeMovement:
    asset_class = (
        AssetClass.TESOURO if row.product.lower().startswith("tesouro") else AssetClass.RENDA_FIXA
    )
    if kind is HoldingEntryKind.WITHDRAWAL and not row.value:
        # A B3 manda o vencimento com valor zerado: encerra pelo valor que houver.
        return FixedIncomeMovement(
            product=row.product[:120],
            asset_class=asset_class,
            entry=HoldingEntry(row.day, HoldingEntryKind.CLOSE, Money.zero(Currency.BRL)),
        )
    if row.value is None or row.value <= 0:
        raise RowError("Movimento de renda fixa sem valor.")
    if row.value != row.value.quantize(_CENT):
        raise RowError("Valor com mais de 2 casas decimais.")
    return FixedIncomeMovement(
        product=row.product[:120],
        asset_class=asset_class,
        entry=HoldingEntry(row.day, kind, Money(row.value, Currency.BRL)),
    )


def _income_kind(movement: str) -> IncomeKind | None:
    for prefix, kind in _INCOME_PREFIXES:
        if movement.startswith(prefix):
            return kind
    return None


def _to_income(row: _Row, kind: IncomeKind) -> IncomeEvent:
    if row.ticker is None:
        raise RowError("Provento sem código de negociação (cadastre em Renda fixa e outros).")
    if row.value is None:
        raise RowError("Provento sem valor creditado.")
    if row.value != row.value.quantize(_CENT):
        raise RowError("Valor creditado com mais de 2 casas decimais.")
    return IncomeEvent(
        pay_date=row.day,
        ticker=row.ticker,
        kind=kind,
        amount=Money(row.value, Currency.BRL),
        quantity=row.quantity,
    )
