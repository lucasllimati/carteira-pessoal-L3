"""O que o extrato da conta da corretora diz em cada linha (Rico e XP): provento, reembolso de
ação alugada, taxa do aluguel, compra e venda, ou dinheiro que a pessoa mandou.

O texto traz o código do ativo e as cotas ("RENDIMENTOS DE CLIENTES HGLG11 S/ 160"), então não
há palpite: o que não tem esse formato fica sem resposta. Só textos normalizados.
"""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import timedelta
from decimal import Decimal
from enum import StrEnum

from carteira.domain.finance.categories import BROKER_CATEGORY
from carteira.domain.income import IncomeEvent, IncomeKind
from carteira.domain.income_auto import ticker_from_isin

INCOME_CATEGORY = "Rendimentos"


class CreditKind(StrEnum):
    INCOME = "income"
    REIMBURSEMENT = "reimbursement"  # provento da ação que estava alugada
    LENDING = "lending"  # taxa que a pessoa recebe por alugar a ação
    TRADES = "trades"  # liquidação de compras e vendas
    TRANSFER = "transfer"  # dinheiro da pessoa entrando ou saindo


@dataclass(frozen=True, slots=True)
class BrokerCredit:
    kind: CreditKind
    ticker: str | None = None  # no aluguel vem só a raiz ("ITSA")
    income: IncomeKind | None = None
    quantity: Decimal | None = None


_KINDS = (
    (r"RENDIMENTOS?", IncomeKind.FII_INCOME),
    (r"JUROS (?:S/|SOBRE)(?: O)? ?CAPITAL(?: PROPRIO)?|JCP", IncomeKind.JCP),
    (r"DIVIDENDOS?", IncomeKind.DIVIDEND),
)
_INCOME = tuple(
    (
        re.compile(
            rf"^(?:CREDITO (?:DE )?)?(?:{words})(?: DE CLIENTES?)? "
            r"([A-Z][A-Z0-9]{3}\d{1,2})(?: S/ ?([\d.]+))?$"
        ),
        kind,
    )
    for words, kind in _KINDS
)
_REIMBURSED = re.compile(r"\bREEMBOLSO DE EVENTO (BR[A-Z0-9]{10})\b")
_LENDING = re.compile(r"\bTAXA DE REMUNERACAO BTC ([A-Z][A-Z0-9]{3})\b")
_TRADES = re.compile(r"\bOPERACOES EM BOLSA\b|\bLIQUIDACAO (?:DE |DA )?(?:BOLSA|OPERACOES|NOTA)\b")
_TRANSFER = re.compile(r"\b(?:RECEBIMENTO|RETIRADA|ENVIO) DE TED\b|^(?:TED|PIX)\b")

SUBCATEGORY = {
    IncomeKind.FII_INCOME: "Rendimentos de FII",
    IncomeKind.JCP: "JCP",
    IncomeKind.DIVIDEND: "Dividendos",
}
REIMBURSED_SUBCATEGORY = "Reembolso de ação alugada"
LENDING_SUBCATEGORY = "Aluguel de ações"
TRADES_SUBCATEGORY = "Compra e venda de ativos"
TRANSFER_SUBCATEGORY = "Dinheiro que entrou ou saiu"


def read_credit(text: str, amount: Decimal) -> BrokerCredit | None:
    """O que a linha é (`text` normalizado); `None` = nenhum formato conhecido. Provento e aluguel
    só na entrada: a saída com o mesmo texto é estorno, e aí quem decide é a pessoa."""
    if amount > 0:
        for pattern, income in _INCOME:
            if found := pattern.search(text):
                units = (found.group(2) or "").replace(".", "")
                quantity = Decimal(units) if units and int(units) > 0 else None
                return BrokerCredit(CreditKind.INCOME, found.group(1), income, quantity)
        if found := _REIMBURSED.search(text):
            ticker = ticker_from_isin(found.group(1))
            return BrokerCredit(CreditKind.REIMBURSEMENT, ticker) if ticker else None
        if found := _LENDING.search(text):
            return BrokerCredit(CreditKind.LENDING, found.group(1))
    if _TRADES.search(text):
        return BrokerCredit(CreditKind.TRADES)
    return BrokerCredit(CreditKind.TRANSFER) if _TRANSFER.search(text) else None


def labels(credit: BrokerCredit) -> tuple[str, str]:
    """Categoria e subcategoria da linha."""
    if credit.income is not None:
        return INCOME_CATEGORY, SUBCATEGORY[credit.income]
    return {
        CreditKind.REIMBURSEMENT: (INCOME_CATEGORY, REIMBURSED_SUBCATEGORY),
        CreditKind.LENDING: (INCOME_CATEGORY, LENDING_SUBCATEGORY),
        CreditKind.TRADES: (BROKER_CATEGORY, TRADES_SUBCATEGORY),
        CreditKind.TRANSFER: (BROKER_CATEGORY, TRANSFER_SUBCATEGORY),
    }[credit.kind]


# O banco pode mostrar o crédito um dia antes ou alguns depois do pagamento.
_BEFORE, _AFTER = timedelta(days=5), timedelta(days=1)


def pair[K](
    received: Sequence[tuple[K, IncomeEvent]], events: Sequence[IncomeEvent]
) -> dict[K, int]:
    """Crédito → posição do provento lançado que é o mesmo, um a um: mesmo ativo e tipo, nos dias
    em volta. O valor igual vem primeiro, depois o dia mais perto."""
    options = sorted(
        (
            (
                event.amount.amount != credit.amount.amount,
                abs((event.pay_date - credit.pay_date).days),
                at,
                index,
            )
            for at, (_, credit) in enumerate(received)
            for index, event in enumerate(events)
            if event.ticker == credit.ticker
            and event.reimbursement == credit.reimbursement
            and (event.kind is credit.kind or credit.kind is IncomeKind.OTHER)
            and credit.pay_date - _BEFORE <= event.pay_date <= credit.pay_date + _AFTER
        ),
    )
    found: dict[K, int] = {}
    used: set[int] = set()
    for _, _, at, index in options:
        key = received[at][0]
        if key not in found and index not in used:
            found[key] = index
            used.add(index)
    return found
