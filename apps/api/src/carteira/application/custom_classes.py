"""Classes criadas pela pessoa (ADR 0035): criar, renomear e apagar.

- O nome é livre; a classe-base diz de qual o imposto segue e não muda depois (mudar a base
  mudaria o imposto de ativos já lançados sem a pessoa perceber): apague e crie outra.
- Valem em todas as carteiras da pessoa; as metas (%) são de cada carteira.
- Apagar devolve ativos e investimentos à classe-base e soma a meta na dela.
"""

import uuid

from carteira.adapters.persistence.repositories import (
    AssetRepository,
    AuditRepository,
    LedgerRepository,
)
from carteira.application.allocation import (
    CLASS_LABEL,
    load_classes,
)
from carteira.application.holdings import clean_text, looks_like_account
from carteira.domain.errors import InvalidTransactionError
from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import AssetClass, classes_for, require_class_for_currency
from carteira.domain.portfolio.custom_classes import (
    ClassNotFoundError,
    CustomClass,
    class_order,
)

MAX_CLASSES = 20
MAX_NAME = 40


def list_classes(asset_repo: AssetRepository, user_id: uuid.UUID) -> list[CustomClass]:
    return sorted(
        load_classes(asset_repo, user_id).custom.values(),
        key=lambda item: class_order(item.currency, item),
    )


def create_class(  # noqa: PLR0917 - repositórios + dados da classe
    ledger_repo: LedgerRepository,
    asset_repo: AssetRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    name: str,
    currency: Currency,
    base: AssetClass,
) -> CustomClass:
    require_class_for_currency(base, currency)
    ledger_repo.lock_user(user_id)  # o limite e o nome repetido não correm com outro pedido
    existing = list_classes(asset_repo, user_id)
    if len(existing) >= MAX_CLASSES:
        raise InvalidTransactionError(f"Até {MAX_CLASSES} classes. Apague uma para criar outra.")
    cleaned = checked_name(name, currency, existing)
    row = asset_repo.add_custom(
        user_id, name=cleaned, currency=currency.value, base_class=base.value
    )
    audit.record(user_id, "class.created", CLASS_LABEL[base])
    return CustomClass(row.id, cleaned, currency, base)


def rename_class(  # noqa: PLR0917 - repositórios + dados da classe
    ledger_repo: LedgerRepository,
    asset_repo: AssetRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    class_id: uuid.UUID,
    name: str,
) -> None:
    ledger_repo.lock_user(user_id)
    existing = list_classes(asset_repo, user_id)
    found = _mine(existing, class_id)
    cleaned = checked_name(name, found.currency, [c for c in existing if c.id != class_id])
    asset_repo.rename_custom(user_id, class_id, cleaned)
    audit.record(user_id, "class.renamed", CLASS_LABEL[found.base])


def delete_class(
    ledger_repo: LedgerRepository,
    asset_repo: AssetRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    class_id: uuid.UUID,
) -> None:
    ledger_repo.lock_user(user_id)
    found = _mine(list_classes(asset_repo, user_id), class_id)
    asset_repo.delete_custom(user_id, class_id)
    audit.record(user_id, "class.deleted", f"Volta para {CLASS_LABEL[found.base]}")


def _mine(existing: list[CustomClass], class_id: uuid.UUID) -> CustomClass:
    found = next((item for item in existing if item.id == class_id), None)
    if found is None:
        raise ClassNotFoundError("Classe não encontrada.")
    return found


def checked_name(name: str, currency: Currency, others: list[CustomClass]) -> str:
    """O nome limpo; recusa vazio, dado bancário e o que já existe na mesma moeda."""
    cleaned = clean_text(name, "Nome", MAX_NAME)
    if not cleaned:
        raise InvalidTransactionError("Dê um nome à classe.")
    if looks_like_account(cleaned.replace("_", " ")):
        raise InvalidTransactionError("Não coloque número de conta, agência ou CPF no nome.")
    taken = {CLASS_LABEL[item] for item in classes_for(currency)}
    taken |= {item.name for item in others if item.currency == currency}
    if cleaned.casefold() in {item.casefold() for item in taken}:
        raise InvalidTransactionError(f"Já existe uma classe chamada {cleaned}.")
    return cleaned
