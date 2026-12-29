"""Repositórios: toda consulta a dado de usuário filtra por `user_id` aqui (regra sql.md).

Um arquivo por área; quem usa importa daqui.
"""

from carteira.adapters.persistence.repositories.assets import (
    AssetGroupRepository,
    AssetProfileRepository,
    AssetRepository,
    AssetSettingsRepository,
    TickerAliasRepository,
    WatchlistRepository,
)
from carteira.adapters.persistence.repositories.base import (
    EXCLUSION_INSERT_SIZE,
    INSERT_BATCH_SIZE,
    KEY_QUERY_SIZE,
    MAX_STORED_MONEY,
    kept_gross,
    to_corporate_event,
    to_holding_entry,
    to_income_event,
    to_rights_move,
    to_trade,
)
from carteira.adapters.persistence.repositories.events import (
    CorporateEventRepository,
    SubscriptionRightsRepository,
)
from carteira.adapters.persistence.repositories.holdings import HoldingRepository
from carteira.adapters.persistence.repositories.income import IncomeRepository
from carteira.adapters.persistence.repositories.ledger import LedgerRepository, NoteShare
from carteira.adapters.persistence.repositories.market import (
    IndexRateRepository,
    PriceHistoryRepository,
)
from carteira.adapters.persistence.repositories.notes import (
    NOTE_SOURCE,
    BrokerageNoteRepository,
    LendingRepository,
)
from carteira.adapters.persistence.repositories.planning import (
    AllocationRepository,
    AssetGoalRepository,
    ConcentrationRepository,
    ContributionPlanRepository,
    DollarConversionRepository,
    RebalanceReminder,
    RebalanceRepository,
    ReserveRepository,
)
from carteira.adapters.persistence.repositories.tax import TaxRepository
from carteira.adapters.persistence.repositories.users import (
    MAIN_PORTFOLIO_NAME,
    AuditRepository,
    InviteRepository,
    PasswordResetRepository,
    SessionRepository,
    TwoFactorRepository,
    UserRepository,
)

__all__ = [
    "EXCLUSION_INSERT_SIZE",
    "INSERT_BATCH_SIZE",
    "KEY_QUERY_SIZE",
    "MAIN_PORTFOLIO_NAME",
    "MAX_STORED_MONEY",
    "NOTE_SOURCE",
    "AllocationRepository",
    "AssetGoalRepository",
    "AssetGroupRepository",
    "AssetProfileRepository",
    "AssetRepository",
    "AssetSettingsRepository",
    "AuditRepository",
    "BrokerageNoteRepository",
    "ConcentrationRepository",
    "ContributionPlanRepository",
    "CorporateEventRepository",
    "DollarConversionRepository",
    "HoldingRepository",
    "IncomeRepository",
    "IndexRateRepository",
    "InviteRepository",
    "LedgerRepository",
    "LendingRepository",
    "NoteShare",
    "PasswordResetRepository",
    "PriceHistoryRepository",
    "RebalanceReminder",
    "RebalanceRepository",
    "ReserveRepository",
    "SessionRepository",
    "SubscriptionRightsRepository",
    "TaxRepository",
    "TickerAliasRepository",
    "TwoFactorRepository",
    "UserRepository",
    "WatchlistRepository",
    "kept_gross",
    "to_corporate_event",
    "to_holding_entry",
    "to_income_event",
    "to_rights_move",
    "to_trade",
]
