"""Posição de direitos e recibos de subscrição da carteira em uso (ADR 0030).

Junta os movimentos gravados pelo extrato da B3 com as conversões (eventos de subscrição
do código principal, a "Atualização") e monta a posição pelo domínio. Só leitura.
"""

import uuid

from carteira.adapters.persistence.repositories import (
    CorporateEventRepository,
    SubscriptionRightsRepository,
)
from carteira.domain.ledger import CorporateEventKind
from carteira.domain.portfolio.rights import Conversion, RightsPosition, rights_positions


def load_rights(
    rights_repo: SubscriptionRightsRepository,
    events_repo: CorporateEventRepository,
    user_id: uuid.UUID,
) -> list[RightsPosition]:
    moves = rights_repo.list_moves(user_id)
    if not moves:
        return []
    conversions = [
        Conversion(row.event_date, row.ticker, row.quantity)
        for row in events_repo.list_rows(user_id)
        if row.kind == CorporateEventKind.SUBSCRIPTION.value
    ]
    return rights_positions(moves, conversions)
