"""Ler a frase de um lançamento novo com o que a pessoa já tem. Só leitura: nada é gravado.

- **Conta:** a escrita na frase (nome ou banco); sem ela, a do último com o mesmo nome. "No cartão"
  e "3x" pedem um cartão; Pix, boleto e débito, uma conta. Sem certeza, a tela mantém a dela.
- **Categoria:** a do último com o mesmo nome; senão a subcategoria ou a categoria escrita; senão
  a regra; senão a palavra conhecida (`domain/finance/guess.py`).
- **Valor:** sem número na frase, o do último com o mesmo nome, e a tela diz isso.
- **Parecido:** outro do mesmo valor a até 3 dias, para não lançar o que o banco já trouxe.
"""

import re
import uuid
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from carteira.adapters.persistence.models import FinanceAccountRow, FinanceTransactionRow
from carteira.application.finance.automatic import MONTHS
from carteira.application.finance.categorize import rules
from carteira.application.finance.context import DESCRIPTION, TITLE, Finance
from carteira.application.finance.transactions import TransactionView, view
from carteira.domain.calendar import YearMonth
from carteira.domain.finance.accounts import AccountKind
from carteira.domain.finance.categories import CategoryKind
from carteira.domain.finance.guess import by_word, payee
from carteira.domain.finance.payment_way import PaymentWay
from carteira.domain.finance.phrase import Phrase, read_phrase, tidy
from carteira.domain.finance.rules import pick, strip_numbers
from carteira.domain.finance.text import normalize
from carteira.domain.finance.typed import SAME_DAYS
from carteira.domain.money import Currency

# Palavras de nome de conta que não dizem qual é.
_COMMON = frozenset(
    re.findall(
        r"\w+",
        "A BANCO CARTAO CONTA CORRENTE CREDITO DA DE DEBITO DIGITAL DO E MASTERCARD MINHA MEU"
        " PAGAMENTO POUPANCA VISA",
    )
)
_MIN_WORD = 2


@dataclass(frozen=True, slots=True)
class PhraseRead:
    name: str
    amount: Decimal | None  # sem sinal; o total da compra
    incoming: bool
    posted_on: date
    account_id: uuid.UUID | None
    category_id: uuid.UUID | None
    subcategory_id: uuid.UUID | None
    installments: int | None
    paid_with: PaymentWay | None
    amount_from_last: bool
    last: TransactionView | None  # de onde vieram a categoria e a conta
    similar: TransactionView | None  # pode já ser este


def _words(name: str) -> set[str]:
    return {
        word
        for word in re.findall(r"[A-Z0-9]+", normalize(name))
        if len(word) >= _MIN_WORD and word not in _COMMON
    }


def _is_card(account: FinanceAccountRow) -> bool:
    return account.kind == AccountKind.CREDIT_CARD.value


def _said_accounts(
    accounts: Sequence[FinanceAccountRow], name: str
) -> tuple[list[FinanceAccountRow], str]:
    """(as contas que a frase cita, o nome sem elas). Só vale depois de "no", "do", "pela"… ou
    no fim da frase: "Inter" no meio de outro nome não é a conta."""
    found: dict[uuid.UUID, tuple[int, FinanceAccountRow]] = {}
    cut = name
    plain = normalize(name).split()
    original = name.split()
    if len(plain) != len(original):
        return [], name
    used: set[int] = set()
    for index, word in enumerate(plain):
        led = index > 0 and plain[index - 1] in {"NO", "NA", "DO", "DA", "PELO", "PELA"}
        if index == 0 or not (led or index == len(plain) - 1 or index - 1 in used):
            continue
        for account in accounts:
            if word in _words(account.name) | _words(account.institution):
                times, _ = found.get(account.id, (0, account))
                found[account.id] = (times + 1, account)
                used.add(index)
    if found:
        cut = tidy(" ".join(w for i, w in enumerate(original) if i not in used))
        best = max(times for times, _ in found.values())
        return [account for times, account in found.values() if times == best], cut
    return [], name


def _account(
    phrase: Phrase,
    accounts: Sequence[FinanceAccountRow],
    said: Sequence[FinanceAccountRow],
    last: FinanceTransactionRow | None,
) -> FinanceAccountRow | None:
    """A única que serve ou, entre várias, a do último; sem certeza, nenhuma."""

    def fits(account: FinanceAccountRow) -> bool:
        if phrase.way is PaymentWay.CASH:
            return not _is_card(account)
        return _is_card(account) if phrase.card else phrase.way is None or not _is_card(account)

    if not said and phrase.way is PaymentWay.CASH:
        said = [a for a in accounts if a.kind == AccountKind.CASH.value]
    asked = phrase.card or phrase.way is not None
    choices = [a for a in said or accounts if fits(a)]
    if len(choices) == 1 and (said or asked):
        return choices[0]
    return next((a for a in choices if last is not None and a.id == last.account_id), None)


def _category(
    fin: Finance, name: str, amount: Decimal, account_id: uuid.UUID | None
) -> tuple[uuid.UUID | None, uuid.UUID | None]:
    text, side = normalize(name), CategoryKind.INCOME if amount > 0 else CategoryKind.EXPENSE
    kinds = {c.id: c for c in fin.repo.categories(fin.user_id) if c.kind == side.value}

    def written(label: str) -> bool:
        wanted = normalize(label)
        return bool(wanted) and re.search(rf"(?<!\w){re.escape(wanted)}(?!\w)", text) is not None

    for sub in fin.repo.subcategories(fin.user_id):
        if sub.category_id in kinds and written(sub.name):
            return sub.category_id, sub.id
    for category in kinds.values():
        if written(category.name):
            return category.id, None
    if account_id is not None:
        rule = pick(rules(fin), text, account_id, amount)
        if rule is not None and rule.category_id in kinds:
            return rule.category_id, rule.subcategory_id
    known = by_word(text, amount)
    return next((key for key, c in kinds.items() if c.name == known), None), None


def _last(
    fin: Finance, rows: Sequence[FinanceTransactionRow], name: str, *, incoming: bool
) -> FinanceTransactionRow | None:
    """O mais novo com o mesmo nome (o que a pessoa deu ou o do banco), no mesmo sentido."""
    wanted = strip_numbers(normalize(name))
    if not wanted:
        return None
    for row in sorted(rows, key=lambda r: (r.posted_on, str(r.id)), reverse=True):
        if (row.amount > 0) != incoming or row.transfer_id is not None:
            continue
        names = [payee(normalize(fin.open(DESCRIPTION, row.description)))]
        if row.title:
            names.append(normalize(fin.open(TITLE, row.title)))
        if wanted in {strip_numbers(text) for text in names}:
            return row
    return None


def read_entry_phrase(fin: Finance, text: str, today: date) -> PhraseRead:
    phrase = read_phrase(text, today)
    accounts = [a for a in fin.repo.accounts(fin.user_id) if not a.is_archived]
    said, name = _said_accounts(accounts, phrase.name)
    start = YearMonth.from_date(today).shift(-MONTHS).first_day()
    rows = fin.repo.transactions(
        fin.user_id, start=start, account_ids={account.id for account in accounts}
    )
    last = _last(fin, rows, name, incoming=phrase.incoming)
    account = _account(phrase, accounts, said, last)
    amount = phrase.amount
    if amount is None and last is not None:
        amount = abs(last.amount)
    signed = (amount or Decimal(1)) * (1 if phrase.incoming else -1)
    category: uuid.UUID | None
    subcategory: uuid.UUID | None
    if last is not None and last.category_id is not None:
        category, subcategory = last.category_id, last.subcategory_id
    else:
        category, subcategory = _category(fin, name, signed, account.id if account else None)
    similar = None
    if amount is not None and phrase.installments is None:
        near = [
            row
            for row in rows
            if row.amount == signed and abs((row.posted_on - phrase.day).days) <= SAME_DAYS
        ]
        similar = min(
            near, key=lambda r: (abs((r.posted_on - phrase.day).days), str(r.id)), default=None
        )
    money = {a.id: Currency(a.currency) for a in accounts}

    def shown(row: FinanceTransactionRow | None) -> TransactionView | None:
        return view(fin, row, money[row.account_id]) if row else None

    return PhraseRead(
        name=name,
        amount=amount,
        incoming=phrase.incoming,
        posted_on=phrase.day,
        account_id=account.id if account else None,
        category_id=category,
        subcategory_id=subcategory,
        installments=phrase.installments,
        paid_with=None if account is not None and _is_card(account) else phrase.way,
        amount_from_last=phrase.amount is None and amount is not None,
        last=shown(last),
        similar=shown(similar),
    )
