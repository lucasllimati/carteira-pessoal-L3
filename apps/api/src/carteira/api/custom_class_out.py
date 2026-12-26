"""A classe criada pela pessoa como sai na API: em posições, classes, metas e investimentos."""

import uuid

from pydantic import BaseModel

from carteira.domain.portfolio.custom_classes import ClassKey, CustomClass


class CustomClassRef(BaseModel):
    id: uuid.UUID
    name: str


class CustomClassOut(CustomClassRef):
    currency: str
    base_class: str


def custom_out(item: CustomClass) -> CustomClassOut:
    return CustomClassOut(
        id=item.id, name=item.name, currency=item.currency.value, base_class=item.base.value
    )


def custom_ref(key: ClassKey | None) -> CustomClassRef | None:
    """Nulo na classe fixa; `asset_class`, ao lado, traz sempre a classe-base."""
    return CustomClassRef(id=key.id, name=key.name) if isinstance(key, CustomClass) else None
