"""O filtro de classe das séries: `asset_class` e, na classe criada pela pessoa, `custom_class`."""

import uuid
from collections.abc import Sequence

from fastapi import HTTPException, status

from carteira.adapters.persistence.repositories import AssetRepository
from carteira.application.allocation import load_classes
from carteira.domain.errors import DomainError
from carteira.domain.money import Currency
from carteira.domain.portfolio.classes import AssetClass, classes_for
from carteira.domain.portfolio.custom_classes import ClassKey, ClassNotFoundError


def _refused(message: str) -> HTTPException:
    return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, message)


def chosen_class(
    asset_repo: AssetRepository,
    user_id: uuid.UUID,
    asset_class: str | None,
    custom_class: uuid.UUID | None,
    currencies: Sequence[Currency],
) -> ClassKey | None:
    """`None` = todas. Classe que não existe em nenhuma das moedas ou não combina com a base =
    422; classe criada de outra pessoa = 404."""
    if asset_class is None:
        if custom_class is not None:
            raise _refused("Informe a classe-base da classe criada.")
        return None
    base = AssetClass(asset_class)
    if not any(base in classes_for(currency) for currency in currencies):
        raise _refused("Essa classe não existe nessa moeda.")
    if custom_class is None:
        return base
    classes = load_classes(asset_repo, user_id)
    try:
        own = classes.mine(custom_class).currency
        return classes.require(custom_class, base, own if own in currencies else currencies[0])
    except ClassNotFoundError as exc:
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from None
    except DomainError as exc:
        raise _refused(str(exc)) from None
