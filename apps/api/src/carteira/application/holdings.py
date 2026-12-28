"""Investimentos acompanhados pelo valor: cadastro, movimentos e resumos.

- Renda fixa, Tesouro, fundos, cripto e saldo em conta não têm cotação: valor e
  rendimento saem dos aportes, resgates e saldos informados (`domain/holdings.py`).
- Investimentos marcados como reserva de emergência ficam fora do patrimônio, das
  classes, das metas e do plano de aporte (ver `reserve.py`).
- Toda mudança trava o usuário (como as importações) e vai para a auditoria com o
  nome do investimento, sem valores.
- O movimento importado (extrato da B3) pode ser excluído, sozinho ou com o investimento:
  a linha fica lembrada (`import_exclusions`), e importar de novo não a traz de volta. O
  cadastro (nome, classe, instituição, reserva) pode ser editado sempre.
"""

import re
import unicodedata
import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal

from carteira.adapters.persistence.models import HoldingEntryRow, HoldingRow
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    HoldingRepository,
    LedgerRepository,
    to_holding_entry,
)
from carteira.application.dedupe import (
    Occurrences,
    first_free_key,
    holding_entry_fields,
    key_for,
    statement_line_fields,
)
from carteira.application.limits import (
    MAX_HOLDING_ENTRIES_PER_USER,
    MAX_HOLDINGS_PER_USER,
    MAX_IMPORT_EXCLUSIONS_PER_USER,
    check_entry_ranges,
    require_room,
)
from carteira.domain.calendar import YearMonth
from carteira.domain.errors import DomainError, InvalidTransactionError
from carteira.domain.fixed_income import Indexer, IndexKind, TreasuryBond
from carteira.domain.holdings import (
    HoldingEntry,
    HoldingEntryKind,
    HoldingSummary,
    MonthYield,
    monthly_yield,
    summarize_holding,
)
from carteira.domain.ledger import require_business_date
from carteira.domain.money import Currency, Money
from carteira.domain.portfolio.classes import AssetClass, require_class_for_currency
from carteira.domain.portfolio.cnpj import clean_cnpj
from carteira.domain.portfolio.custom_classes import CustomClass, PersonClasses
from carteira.domain.tax.fixed_income import TaxRegime
from carteira.domain.tax.pension import PensionPlan, PensionRegime

MAX_NAME = 80
MAX_RATE_LABEL = 40
MAX_HOLDING_DESCRIPTION = 300
MAX_TREASURY_QUANTITY = Decimal(1_000_000)
_TREASURY_PLACES = 2  # o Tesouro Direto negocia em centésimos de título
# Texto livre não é lugar de dado bancário: "ag 0001", "cc 1234", "12345-6", CPF.
_ACCOUNT_LIKE = re.compile(
    r"\b(?:ag(?:[eê]ncia)?|c/?c|conta|cpf)\b\W{0,3}\d|\d{4,}-\d|\d{3}\.\d{3}\.\d{3}-?\d{2}",
    re.IGNORECASE,
)
# `kind` da linha de renda fixa em `import_exclusions`.
FIXED_INCOME_LINE = "fixed"
ENTRY_LABEL = {
    HoldingEntryKind.DEPOSIT: "aporte",
    HoldingEntryKind.WITHDRAWAL: "resgate",
    HoldingEntryKind.BALANCE: "saldo",
    HoldingEntryKind.CLOSE: "encerramento",
}


class HoldingNotFoundError(DomainError):
    """Investimento inexistente ou de outro usuário."""


class HoldingEntryNotFoundError(DomainError):
    """Movimento inexistente ou de outro usuário."""


@dataclass(frozen=True, slots=True)
class HoldingDraft:
    """Cadastro de um investimento, já validado."""

    name: str
    asset_class: AssetClass
    currency: Currency
    institution: str | None
    is_emergency_reserve: bool
    maturity_date: date | None = None
    rate_label: str | None = None
    indexer: Indexer | None = None
    treasury: tuple[TreasuryBond, Decimal] | None = None  # título e quantidade
    tax_regime: TaxRegime | None = None  # para o líquido estimado (caso rf-001)
    pension_plan: PensionPlan | None = None  # PGBL ou VGBL (caso previdencia-001)
    pension_regime: PensionRegime | None = None
    fund: tuple[str, Decimal] | None = None  # CNPJ do fundo e quantas cotas (cota da CVM)
    # Classe criada pela pessoa (ADR 0035); `asset_class` é a base dela.
    custom_class_id: uuid.UUID | None = None
    # O pedido não falou da classe criada (aba antiga): na edição, fica a que estava.
    keep_custom_class: bool = False
    # Caixinha e para que ela é. Nulos (o pedido não falou deles): na edição, ficam como estão.
    is_box: bool | None = None
    description: str | None = None

    def __post_init__(self) -> None:
        if self.maturity_date is not None:
            require_business_date(self.maturity_date, "Vencimento")
        if self.indexer is not None and self.currency is not Currency.BRL:
            raise InvalidTransactionError("Indexador só para investimento em reais.")
        if self.treasury is not None:
            check_treasury(self.treasury, self.currency, self.maturity_date)
        rate = clean_text(self.rate_label or "", "Taxa combinada", MAX_RATE_LABEL)
        object.__setattr__(self, "rate_label", rate or None)
        object.__setattr__(self, "name", clean_text(self.name, "Nome"))
        if not self.name:
            raise InvalidTransactionError("Dê um nome ao investimento.")
        institution = clean_text(self.institution or "", "Instituição")
        object.__setattr__(self, "institution", institution or None)
        if self.description is not None:
            told = clean_text(self.description, "Descrição", MAX_HOLDING_DESCRIPTION)
            object.__setattr__(self, "description", told)
        if self.is_box and (
            self.asset_class is not AssetClass.RENDA_FIXA or self.currency is not Currency.BRL
        ):
            raise InvalidTransactionError("Caixinha fica na classe Renda fixa, em reais.")
        for text in (self.name, institution, rate, self.description or ""):
            if looks_like_account(text):
                raise InvalidTransactionError(
                    "Não coloque número de conta, agência ou CPF no nome, na instituição, na "
                    "taxa ou na descrição."
                )
        require_class_for_currency(self.asset_class, self.currency)
        check_tax_regime(self.tax_regime, self.asset_class, self.currency)
        self._check_pension()
        self._check_fund()

    def _check_pension(self) -> None:
        if self.pension_plan is None:
            if self.pension_regime is not None:
                raise InvalidTransactionError("Escolha PGBL ou VGBL antes do regime.")
            return
        if self.asset_class is not AssetClass.FUNDOS or self.currency is not Currency.BRL:
            raise InvalidTransactionError("Previdência fica na classe Fundos, em reais.")

    def _check_fund(self) -> None:
        if self.fund is None:
            return
        cnpj, quotas = clean_cnpj(self.fund[0]), self.fund[1]
        if cnpj is None:
            raise InvalidTransactionError("Informe o CNPJ do fundo e quantas cotas você tem.")
        if self.asset_class is not AssetClass.FUNDOS or self.currency is not Currency.BRL:
            raise InvalidTransactionError("Cota da CVM só para a classe Fundos, em reais.")
        if not quotas.is_finite() or quotas <= 0:
            raise InvalidTransactionError("Quantidade de cotas inválida.")
        object.__setattr__(self, "fund", (cnpj, quotas))


TAXED_CLASSES = frozenset({AssetClass.RENDA_FIXA, AssetClass.TESOURO})


def check_tax_regime(regime: TaxRegime | None, asset_class: AssetClass, currency: Currency) -> None:
    """Tributação só para renda fixa e Tesouro em reais; Tesouro é sempre tabela regressiva."""
    if regime is None:
        return
    if asset_class not in TAXED_CLASSES or currency is not Currency.BRL:
        raise InvalidTransactionError("Tributação só para renda fixa e Tesouro em reais.")
    if asset_class is AssetClass.TESOURO and regime is not TaxRegime.REGRESSIVE:
        raise InvalidTransactionError("Tesouro Direto segue a tabela regressiva.")


def tax_regime_of(view: "HoldingView") -> TaxRegime | None:
    """A tributação informada; no Tesouro, a tabela regressiva mesmo sem informar."""
    if view.currency is not Currency.BRL or view.asset_class not in TAXED_CLASSES:
        return None
    if view.tax_regime is not None:
        return view.tax_regime
    return TaxRegime.REGRESSIVE if view.asset_class is AssetClass.TESOURO else None


@dataclass(frozen=True, slots=True)
class EntryView:
    id: uuid.UUID
    entry: HoldingEntry
    imported: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class HoldingView:
    id: uuid.UUID
    name: str
    asset_class: AssetClass
    currency: Currency
    institution: str | None
    is_emergency_reserve: bool
    imported: bool
    summary: HoldingSummary
    entries: tuple[EntryView, ...]
    maturity_date: date | None = None
    rate_label: str | None = None
    indexer: Indexer | None = None
    treasury: tuple[TreasuryBond, Decimal] | None = None
    tax_regime: TaxRegime | None = None
    custom_class: CustomClass | None = None
    pension_plan: PensionPlan | None = None
    pension_regime: PensionRegime | None = None
    fund: tuple[str, Decimal] | None = None
    is_box: bool = False
    description: str | None = None

    def monthly(self, until: YearMonth) -> list[MonthYield]:
        return monthly_yield([e.entry for e in self.entries], self.currency, until)


def check_treasury(
    treasury: tuple[TreasuryBond, Decimal], currency: Currency, maturity: date | None
) -> None:
    """Título do Tesouro: em reais, com vencimento e quantidade em centésimos."""
    bond, quantity = treasury
    try:
        TreasuryBond(bond)
    except ValueError:
        raise InvalidTransactionError("Título do Tesouro desconhecido.") from None
    if currency is not Currency.BRL:
        raise InvalidTransactionError("Título do Tesouro é em reais.")
    if maturity is None:
        raise InvalidTransactionError("Informe o vencimento do título do Tesouro.")
    if not isinstance(quantity, Decimal) or not quantity.is_finite():
        raise InvalidTransactionError("Quantidade de títulos inválida.")
    exponent = quantity.as_tuple().exponent
    if isinstance(exponent, int) and exponent < -_TREASURY_PLACES:
        raise InvalidTransactionError("Quantidade de títulos: até 2 casas decimais.")
    if not 0 < quantity <= MAX_TREASURY_QUANTITY:
        raise InvalidTransactionError("Quantidade de títulos fora da faixa aceita.")


def _indexer(row: HoldingRow) -> Indexer | None:
    if row.index_kind is None or row.index_rate is None:
        return None
    return Indexer(IndexKind(row.index_kind), row.index_rate)


def _treasury(row: HoldingRow) -> tuple[TreasuryBond, Decimal] | None:
    if row.treasury_bond is None or row.treasury_quantity is None:
        return None
    return TreasuryBond(row.treasury_bond), row.treasury_quantity


def clean_text(raw: str, field: str, limit: int = MAX_NAME) -> str:
    """Texto curto de cadastro: sem caracteres de controle e espaços repetidos."""
    text = "".join(c for c in raw if not unicodedata.category(c).startswith("C"))
    text = " ".join(text.split())
    if len(text) > limit:
        raise InvalidTransactionError(f"{field}: até {limit} caracteres.")
    return text


_KEYWORD_THEN_NUMBER = re.compile(
    r"\b(?:ag(?:[eê]ncia)?|c/?c|conta|cpf|cnpj|cart[aã]o)\b(?:\W+[^\W\d]+){0,3}\W+\d{5,}",
    re.IGNORECASE,
)
_SEPARATED_DIGITS = re.compile(r"(?<=\d)[\s./-]+(?=\d)")
_LONG_NUMBER = re.compile(r"\d{8,}")


def looks_like_account(text: str) -> bool:
    """Agência, conta, cartão, CPF ou número longo: não vai para texto livre.

    Recusa: palavra-chave (agência, conta, cartão, CPF, CNPJ) seguida de até 3 palavras e
    um número de 5 dígitos ou mais; o formato 12345-6 (qualquer traço); e 8 dígitos ou
    mais seguidos, mesmo com espaços, pontos, barras ou traços no meio. Anos e preços
    ("em 2027", "35,50") passam.
    """
    normalized = unicodedata.normalize("NFKC", text)
    normalized = "".join("-" if unicodedata.category(c) == "Pd" else c for c in normalized)
    if _ACCOUNT_LIKE.search(normalized) or _KEYWORD_THEN_NUMBER.search(normalized):
        return True
    return _LONG_NUMBER.search(_SEPARATED_DIGITS.sub("", normalized)) is not None


def _view(
    row: HoldingRow,
    entries: Sequence[HoldingEntryRow],
    classes: PersonClasses | None = None,
) -> HoldingView:
    currency = Currency(row.currency)
    views = tuple(
        EntryView(
            id=e.id,
            entry=to_holding_entry(e, currency),
            imported=e.import_id is not None,
            created_at=e.created_at,
        )
        for e in entries
    )
    return HoldingView(
        id=row.id,
        name=row.name,
        asset_class=AssetClass(row.asset_class),
        currency=currency,
        institution=row.institution,
        is_emergency_reserve=row.is_emergency_reserve,
        imported=row.source_ref is not None,
        summary=summarize_holding((v.entry for v in views), currency),
        entries=views,
        maturity_date=row.maturity_date,
        rate_label=row.rate_label,
        indexer=_indexer(row),
        treasury=_treasury(row),
        tax_regime=None if row.tax_regime is None else TaxRegime(row.tax_regime),
        custom_class=(
            None
            if classes is None or row.custom_class_id is None
            else classes.custom.get(row.custom_class_id)
        ),
        pension_plan=None if row.pension_plan is None else PensionPlan(row.pension_plan),
        pension_regime=None if row.pension_regime is None else PensionRegime(row.pension_regime),
        fund=(
            None
            if row.fund_cnpj is None or row.fund_quotas is None
            else (row.fund_cnpj, row.fund_quotas)
        ),
        is_box=row.is_box,
        description=row.description,
    )


def list_holdings(
    repo: HoldingRepository, user_id: uuid.UUID, classes: PersonClasses | None = None
) -> list[HoldingView]:
    """Sem `classes`, a classe criada pela pessoa não aparece: só a base (imposto, e as telas
    vistas por outra pessoa)."""
    grouped: defaultdict[uuid.UUID, list[HoldingEntryRow]] = defaultdict(list)
    for entry in repo.entry_rows(user_id):
        grouped[entry.holding_id].append(entry)
    return [_view(row, grouped[row.id], classes) for row in repo.list_rows(user_id)]


def get_holding(
    repo: HoldingRepository,
    user_id: uuid.UUID,
    holding_id: uuid.UUID,
    classes: PersonClasses | None = None,
) -> HoldingView:
    """Só esse investimento e os movimentos dele (DE-12: antes carregava todos)."""
    row = _row_or_raise(repo, user_id, holding_id)
    return _view(row, list(repo.entry_rows(user_id, holding_id)), classes)


def _row_or_raise(repo: HoldingRepository, user_id: uuid.UUID, holding_id: uuid.UUID) -> HoldingRow:
    row = repo.get(user_id, holding_id)
    if row is None:
        raise HoldingNotFoundError("Investimento não encontrado.")
    return row


def _insert_entry(
    repo: HoldingRepository,
    user_id: uuid.UUID,
    holding_id: uuid.UUID,
    entry: HoldingEntry,
) -> uuid.UUID:
    key = first_free_key(
        holding_entry_fields(holding_id, entry),
        lambda keys: repo.existing_entry_keys(user_id, keys),
    )
    return repo.add_entries(user_id, None, [(holding_id, entry, key)])[0]


def create_holding(  # noqa: PLR0917 - repositórios + dados do cadastro
    repo: HoldingRepository,
    ledger_repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    draft: HoldingDraft,
    first_entry: HoldingEntry | None = None,
    classes: PersonClasses | None = None,
) -> uuid.UUID:
    """Cadastra o investimento e, opcionalmente, o primeiro aporte (ou saldo)."""
    if first_entry is not None:
        check_entry_ranges([first_entry])
        if first_entry.amount.currency != draft.currency:
            raise InvalidTransactionError("Movimento em moeda diferente do investimento.")
    ledger_repo.lock_user(user_id)
    require_room(repo.count(user_id), 1, MAX_HOLDINGS_PER_USER)
    _check_custom(draft, classes)
    row = repo.add(
        user_id,
        name=draft.name,
        asset_class=draft.asset_class.value,
        currency=draft.currency.value,
        institution=draft.institution,
        is_emergency_reserve=draft.is_emergency_reserve,
        maturity_date=draft.maturity_date,
        rate_label=draft.rate_label,
        index_kind=None if draft.indexer is None else draft.indexer.kind.value,
        index_rate=None if draft.indexer is None else draft.indexer.rate,
        treasury_bond=None if draft.treasury is None else draft.treasury[0].value,
        treasury_quantity=None if draft.treasury is None else draft.treasury[1],
        tax_regime=None if draft.tax_regime is None else draft.tax_regime.value,
        pension_plan=None if draft.pension_plan is None else draft.pension_plan.value,
        pension_regime=None if draft.pension_regime is None else draft.pension_regime.value,
        fund=draft.fund,
        custom_class_id=draft.custom_class_id,
        is_box=draft.is_box or False,
        description=draft.description or None,
    )
    if first_entry is not None:
        require_room(repo.count_entries(user_id), 1, MAX_HOLDING_ENTRIES_PER_USER)
        _insert_entry(repo, user_id, row.id, first_entry)
    audit.record(user_id, "holding.created", draft.name)
    return row.id


def _check_custom(draft: HoldingDraft, classes: PersonClasses | None) -> None:
    if draft.custom_class_id is not None:
        (classes or PersonClasses()).require(
            draft.custom_class_id, draft.asset_class, draft.currency
        )


def update_holding(  # noqa: PLR0917 - repositórios + dados do cadastro
    repo: HoldingRepository,
    ledger_repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    holding_id: uuid.UUID,
    draft: HoldingDraft,
    classes: PersonClasses | None = None,
) -> None:
    """Edita o cadastro. A moeda não muda: os valores gravados são daquela moeda."""
    ledger_repo.lock_user(user_id)
    row = _row_or_raise(repo, user_id, holding_id)
    if draft.currency.value != row.currency:
        raise InvalidTransactionError("A moeda de um investimento não muda; cadastre outro.")
    _check_custom(draft, classes)
    # Trocar a classe-base tira a classe criada: ela é de outra base.
    if not (draft.keep_custom_class and draft.asset_class.value == row.asset_class):
        row.custom_class_id = draft.custom_class_id
    row.name = draft.name
    row.asset_class = draft.asset_class.value
    row.institution = draft.institution
    row.is_emergency_reserve = draft.is_emergency_reserve
    row.maturity_date = draft.maturity_date
    row.rate_label = draft.rate_label
    row.index_kind = None if draft.indexer is None else draft.indexer.kind.value
    row.index_rate = None if draft.indexer is None else draft.indexer.rate
    row.treasury_bond = None if draft.treasury is None else draft.treasury[0].value
    row.treasury_quantity = None if draft.treasury is None else draft.treasury[1]
    row.tax_regime = None if draft.tax_regime is None else draft.tax_regime.value
    row.pension_plan = None if draft.pension_plan is None else draft.pension_plan.value
    row.pension_regime = None if draft.pension_regime is None else draft.pension_regime.value
    row.fund_cnpj, row.fund_quotas = draft.fund or (None, None)
    if draft.is_box is not None:
        row.is_box = draft.is_box
    elif draft.asset_class is not AssetClass.RENDA_FIXA:
        row.is_box = False  # virou outra classe: não é mais caixinha
    if draft.description is not None:
        row.description = draft.description or None
    audit.record(user_id, "holding.updated", draft.name)


def statement_keys(row: HoldingRow, entries: Iterable[HoldingEntryRow]) -> list[str]:
    """As chaves das linhas do extrato que estes movimentos ocupam. Só o investimento criado por
    importação as tem; o movimento digitado igual ao do arquivo ocupa a linha dele. O saldo
    é sempre digitado: o extrato não traz."""
    if row.source_ref is None:
        return []
    currency = Currency(row.currency)
    occurrences = Occurrences()
    keys = []
    for entry_row in entries:
        entry = to_holding_entry(entry_row, currency)
        if entry.kind is HoldingEntryKind.BALANCE:
            continue
        number = occurrences.of(holding_entry_fields(row.id, entry), entry_row.dedupe_key)
        keys.append(key_for(statement_line_fields(row.source_ref, entry), number))
    return keys


def _remember_lines(
    ledger_repo: LedgerRepository,
    user_id: uuid.UUID,
    row: HoldingRow,
    entries: Iterable[HoldingEntryRow],
) -> None:
    """Lembra as linhas do extrato que saem com estes movimentos."""
    keys = statement_keys(row, entries)
    if keys:
        require_room(
            ledger_repo.count_exclusions(user_id), len(keys), MAX_IMPORT_EXCLUSIONS_PER_USER
        )
        ledger_repo.exclude_lines(user_id, FIXED_INCOME_LINE, keys)


def delete_holding(
    repo: HoldingRepository,
    ledger_repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    holding_id: uuid.UUID,
) -> None:
    """Apaga o investimento e todos os movimentos dele; os importados ficam lembrados."""
    ledger_repo.lock_user(user_id)
    row = _row_or_raise(repo, user_id, holding_id)
    name = row.name
    entries = repo.entry_rows(user_id, holding_id)
    ledger_repo.keep_deleted(user_id, "holding", [row, *entries])
    _remember_lines(ledger_repo, user_id, row, entries)
    repo.delete(user_id, holding_id)
    audit.record(user_id, "holding.deleted", name)


def add_entry(  # noqa: PLR0917 - repositórios + dados do movimento
    repo: HoldingRepository,
    ledger_repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    holding_id: uuid.UUID,
    entry: HoldingEntry,
) -> uuid.UUID:
    check_entry_ranges([entry])
    ledger_repo.lock_user(user_id)
    row = _row_or_raise(repo, user_id, holding_id)
    if entry.amount.currency.value != row.currency:
        raise InvalidTransactionError("Movimento em moeda diferente do investimento.")
    require_room(repo.count_entries(user_id), 1, MAX_HOLDING_ENTRIES_PER_USER)
    entry_id = _insert_entry(repo, user_id, holding_id, entry)
    audit.record(
        user_id,
        "holding.entry_added",
        f"{row.name}: {ENTRY_LABEL[entry.kind]} em {entry.entry_date:%d/%m/%Y}",
    )
    return entry_id


def redeem_all(  # noqa: PLR0917 - repositórios + dados do resgate
    repo: HoldingRepository,
    ledger_repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    holding_id: uuid.UUID,
    on: date,
    amount: Decimal,
) -> None:
    """O resgate total pelo valor que caiu na conta: o saldo do dia passa a ser ele (o rendimento
    fica certo) e o investimento encerra. Os dois movimentos entram juntos ou nenhum entra."""
    ledger_repo.lock_user(user_id)  # dois cliques: o segundo já encontra encerrado
    view = get_holding(repo, user_id, holding_id)
    if amount <= 0:
        raise InvalidTransactionError("O valor do resgate precisa ser maior que zero.")
    if view.summary.closed:
        raise InvalidTransactionError("Este investimento já está encerrado.")
    if any(item.entry.entry_date > on for item in view.entries):
        raise InvalidTransactionError("Há movimento depois desta data: confira antes de encerrar.")
    require_room(repo.count_entries(user_id), 2, MAX_HOLDING_ENTRIES_PER_USER)
    for kind, value in (
        (HoldingEntryKind.BALANCE, amount),
        (HoldingEntryKind.CLOSE, Decimal(0)),
    ):
        entry = HoldingEntry(on, kind, Money(value, view.currency))
        add_entry(repo, ledger_repo, audit, user_id, holding_id, entry)


def delete_entry(  # noqa: PLR0917 - repositórios + ids
    repo: HoldingRepository,
    ledger_repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    holding_id: uuid.UUID,
    entry_id: uuid.UUID,
) -> None:
    ledger_repo.lock_user(user_id)
    row = _row_or_raise(repo, user_id, holding_id)
    entry = repo.get_entry(user_id, entry_id)
    if entry is None or entry.holding_id != holding_id:
        raise HoldingEntryNotFoundError("Movimento não encontrado.")
    _remember_lines(ledger_repo, user_id, row, [entry])
    label = (
        f"{row.name}: {ENTRY_LABEL[HoldingEntryKind(entry.kind)]} em {entry.entry_date:%d/%m/%Y}"
    )
    repo.delete_entry(user_id, entry_id)
    audit.record(user_id, "holding.entry_deleted", label)


def outside_reserve(views: Iterable[HoldingView]) -> list[HoldingView]:
    """Os que contam no patrimônio: fora da reserva e ainda com valor."""
    return [v for v in views if not v.is_emergency_reserve and v.summary.current_value.amount > 0]


def entries_until(view: HoldingView, day: date) -> list[HoldingEntry]:
    return [e.entry for e in view.entries if e.entry.entry_date <= day]


def total_value(views: Iterable[HoldingView], currency: Currency) -> Money:
    total = Money.zero(currency)
    for view in views:
        if view.currency is currency:
            total += view.summary.current_value
    return total
