"""Conta e privacidade (LGPD): exportar dados, encerrar outras sessões e apagar a conta."""

import uuid
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Final, cast

from carteira.adapters.persistence.basket import BasketRepository
from carteira.adapters.persistence.fgts import FgtsRepository
from carteira.adapters.persistence.models import BrokerageNoteFeeRow
from carteira.adapters.persistence.notices import NoticeMarkRepository
from carteira.adapters.persistence.passkeys import PasskeyRepository
from carteira.adapters.persistence.phones import PhoneRepository
from carteira.adapters.persistence.portfolios import PortfolioRepository
from carteira.adapters.persistence.price_alerts import PriceAlertRepository
from carteira.adapters.persistence.reasons import PurchaseReasonRepository
from carteira.adapters.persistence.repositories import (
    AllocationRepository,
    AssetGoalRepository,
    AssetGroupRepository,
    AssetProfileRepository,
    AssetRepository,
    AssetSettingsRepository,
    AuditRepository,
    BrokerageNoteRepository,
    ConcentrationRepository,
    ContributionPlanRepository,
    CorporateEventRepository,
    DollarConversionRepository,
    HoldingRepository,
    IncomeRepository,
    LedgerRepository,
    LendingRepository,
    RebalanceRepository,
    ReserveRepository,
    SessionRepository,
    SubscriptionRightsRepository,
    TaxRepository,
    TickerAliasRepository,
    TwoFactorRepository,
    UserRepository,
    WatchlistRepository,
)
from carteira.adapters.persistence.shares import ShareRepository
from carteira.application.brokerage_notes import fees_by_note
from carteira.core.security import hash_token, verify_password
from carteira.domain.errors import DomainError

EXPORT_FORMAT: Final = "carteira-export"
# v2: + proventos, classes escolhidas, metas e atividade (auditoria).
# v3: + eventos corporativos, renda fixa e outros (com movimentos) e metas da reserva.
# v4: + preço teto e meta na classe de cada ativo (`asset_settings`).
# v5: + lista de acompanhamento (`watchlist`).
# v6: + prejuízo a compensar inicial (`tax_opening_losses`) e a marca de data de
#     liquidação em cada negociação (`is_settlement_date`).
# v7: + se a verificação em duas etapas está ligada (`two_factor`; nunca o segredo nem
#     os códigos de recuperação).
# v8: + carteiras (`portfolios`) e `portfolio_id` em cada linha de dado por carteira.
# v9: + DARFs marcados como pagos (`darf_payments`: mês, data e valores da guia).
# v10: + origem de cada provento (`origin`: manual, import, auto) e o bruto dos estimados
#      (`gross_amount`).
# v11: + estimados excluídos pela pessoa (`income_auto_dismissals`: carteira e chave do
#      anúncio, ADR 0011).
# v12: + cadastro dos ativos (`asset_profiles`: setor, segmento, gestora, administrador
#      e região escolhida, por ativo).
# v13: + trocas de código (`ticker_aliases`: antigo → novo, ADR 0013) e o código original
#      de negociações, eventos e proventos trocados (`ticker_before`).
# v14: + linhas de arquivo corrigidas (`edited_at` em negociações e proventos) e
#      excluídas (`import_exclusions`: carteira, tipo e chave).
# v15: + Finanças (`finance`: contas, categorias, lançamentos, regras e importações,
#      decifrados para a própria pessoa; montado na rota, que tem a chave mestra).
# v16: + cartão (`closing_day`, `due_day`, `credit_limit`, `payment_account_id`) e as
#      colunas da planilha lembradas (`table_mapping`) nas contas de Finanças; origem
#      `table` nos lançamentos.
# v17: + orçamentos de Finanças (`budgets`: categoria, mês ou padrão, valor).
# v18: + previsões de Finanças (`forecasts`: nome, categoria, valor, início, a cada N
#      meses ou só uma vez, fim).
# v19: + metas salvas (`financial_goals`: patrimônio e renda passiva, valor e mês-alvo).
# v20: + `neutral` nas categorias de Finanças (fora dos totais).
# v21: + anúncios de proventos com data com por vir (`income_announcements`).
# v22: + notas de corretagem aplicadas (`brokerage_notes`: número, datas, totais e o que
#      mudou em cada lançamento).
# v23: + a parte de cada venda no IRRF impresso na nota (`withheld`).
# v24: + metas por ativo (`asset_goals`: carteira, ativo, tipo e cada etapa).
# v25: + visão da família (`shares_given` e `shares_received`).
# v26: + vencimento e taxa dos investimentos, objetivos, etiquetas e "conferido".
# v27: + liquidações de aluguel (`lending_settlements`).
# v28: + limites de concentração (`concentration_limits`).
# v29: + comprovantes de Finanças listados (`finance.attachments`: lançamento, tipo,
#      tamanho e data; o conteúdo se baixa na tela).
# v30: + passkeys (`passkeys`: nome, quando, último uso, sincronizada; nunca a chave).
# v31: + valor por cota dos proventos (`income_events.per_share`, ADR 0023).
# v32: + permissão de ver os totais de Finanças nos acessos dados (ADR 0026).
# v33: + meta no exterior de cada carteira (`portfolios.exterior_target_pct`).
# v34: + aporte mensal planejado (`contribution_plans`).
# v35: + CNPJ e razão social no cadastro dos ativos (`asset_profiles`).
# v36: + data de aprovação dos JCPs na B3 (`jcp_approvals`), para o ano do crédito no IRPF.
# v37: + tributação do investimento (`holdings.tax_regime`), para o líquido estimado.
# v38: + lançamentos criados por nota (`brokerage_notes[].trades[].is_created`) e os
#      códigos dados aos títulos das notas (`note_titles`; ADR 0028).
# v39: + quantidade e preço corrigidos pela nota, antes e depois (`brokerage_notes[].trades[]`
#      `previous_quantity`, `applied_quantity`, `previous_price`, `applied_price`) e as linhas
#      que ficaram sem aplicar (`brokerage_notes[].left_out` e `rights_left_out`; ADR 0028).
# v40: + códigos agrupados à mão nos proventos (`asset_groups`: código → principal; ADR 0029).
# v41: + movimentos de direitos e recibos de subscrição (`subscription_rights`; ADR 0030).
# v42: + anotação livre por ativo (`asset_profiles.notes`, a tela do ativo).
# v43: + avisos confirmados pela pessoa (`issue_confirmations`: carteira, tipo, lançamento e
#      a impressão do aviso).
# v44: + grupos do orçamento por % da receita (`finance.budget_groups`: nome, % e categorias).
# v45: + lançamentos recorrentes (`finance.recurring`: modelos; `finance.recurring_months`:
#      o que foi lançado ou pulado em cada mês).
# v46: + `trades.institution` (corretora) e `trades.is_shortfall_accepted` (venda lançada
#      mesmo maior que a posição).
# v47: + `corporate_events[].typed_quantity`: o que a pessoa tinha lançado antes de o extrato
#      confirmar o evento.
# v48: + `sessions[].last_seen_at` e `sessions[].device`.
# v50: + lembrete de rebalancear (`rebalance_reminder`); a v49 está reservada a outra mudança.
# v51: + `simulator_scenarios` (cenários guardados do simulador: nome e premissas).
# v52: + cofrinho nas previsões de Finanças (`forecasts[].saved` e `saved_for`).
# v54: + `loans` em Finanças (dívidas: o contrato); a v53 está reservada a outra mudança.
# v55: + taxa de administração ao ano por ativo (`asset_profiles[].annual_fee_pct`).
# v56: + `rewards` em Finanças (cashback, pontos e milhas).
# v57: + `amortization` em `corporate_events[].kind` (devolução de capital por cota em
#      `unit_cost`).
# v58: + categoria da pessoa por ativo (`asset_profiles[].category`).
# v59: + classes criadas pela pessoa (`custom_classes`; ADR 0035), as metas delas
#      (`custom_class_targets`) e a ligação em `asset_classes[]`, `asset_settings[]` e
#      `holdings[]` (`custom_class_id`).
# v60: + P/VP máximo de cada ativo acompanhado (`watchlist[].max_price_to_book`).
# v61: + reembolso de ação alugada (`income_events[].reimbursement`).
# v62: + aparelhos que recebem avisos (`phone_devices`: nome, desde quando, preços).
# v63: + por que comprei (`purchase_reasons`) e garantias em Finanças (`finance.warranties`).
# v64: + reembolsos ligados aos gastos (`finance.reimbursements`).
# v65: + a parte da pessoa no gasto dividido (`finance.transactions[].own_share`).
# v66: + a receber (`finance.receivables`) pago com a caixinha
# (`finance.box_uses`) e o nome dado a um lançamento (`finance.transactions[].title`).
# v67: + saldo conferido (`finance.balance_checks`) e meses fechados (`finance.closed_months`).
# v68: + quando desistiu de receber (`finance.receivables[].given_up_on`) e se o aviso no celular
# pode dizer quem deve (`phone_notice_details`).
# v69: + subcategorias, para que serve cada gasto (`nature`), gasto fixo, partes de um lançamento
# (`finance.transactions[].parts`) e a parte de cada pessoa (`finance.receivables[].share`).
# v74: + acesso com o relatório do mês (`shares[].allow_report`).
# v75: + previdência (`holdings[].pension_plan` e `pension_regime`).
# v76: + lixeira (`trash`: o que foi apagado há até 30 dias), teto por etiqueta
#      (`finance.tag_limits`), saldos do FGTS (`fgts`), fundo da cota diária
#      (`holdings[].fund_cnpj` e `fund_quotas`) e aviso do dólar (`dollar_below`).
# v77: + saídas de empréstimo sem a volta no mesmo extrato (`loan_exits`).
# v78: + o que alguém adiantou numa entrada (`finance.income_credits`).
# v81: + a fatura escolhida para uma compra no cartão (`finance.chosen_invoices`).
# v83: + quem pagou cada devolução (`finance.reimbursements[].who`), divisões de sempre
#      (`finance.split_rules`) e o total de cada fatura no banco (`finance.invoice_checks`).
# v84: + o que mudou em cada lançamento (`finance.entry_changes`).
# v85: + conversões de dólar (`dollar_conversions`).
# v86: + diário de decisões (o que se decidiu, a espera e o resultado em `purchase_reasons`).
# v89: + o lembrete e as pessoas ligadas (`finance.transactions[].reminder` e `related`)
#      e como pagar o que se deve (`finance.payables[].method`).
# v90: + a forma de pagamento dita pela pessoa (`finance.transactions[].paid_with`).
# v91: + a nota de cada ativo acompanhado (`watchlist[].priority`).
# v92: + comunicados vistos, para depois e dispensados (`notice_marks`).
# v93: + preços da cesta fixa (`basket_prices`).
# v94: + alertas de preço (`price_alerts`).
EXPORT_VERSION: Final = 94
# Palavra digitada para confirmar a exclusão (evita apagar por clique acidental).
DELETE_CONFIRMATION: Final = "APAGAR"

type JsonValue = str | int | bool | list[JsonValue] | dict[str, JsonValue] | None


def _optional_id(value: uuid.UUID | None) -> str | None:
    return None if value is None else str(value)


def _plain(value: Decimal) -> str:
    """Decimal sem expoente nem zeros à direita ("0E-8" → "0"), como no resto da API."""
    return format(value.normalize(), "f")


class ConfirmationMismatchError(DomainError):
    """A confirmação digitada não é a palavra pedida."""


class WrongPasswordError(DomainError):
    """Senha atual incorreta ao confirmar uma ação sensível."""


@dataclass(frozen=True, slots=True)
class AccountData:
    """Repositórios de tudo o que pertence à conta (para a exportação)."""

    users: UserRepository
    sessions: SessionRepository
    ledger: LedgerRepository
    income: IncomeRepository
    assets: AssetRepository
    allocation: AllocationRepository
    audit: AuditRepository
    events: CorporateEventRepository
    holdings: HoldingRepository
    reserve: ReserveRepository
    asset_settings: AssetSettingsRepository
    watchlist: WatchlistRepository
    notices: NoticeMarkRepository
    basket: BasketRepository
    price_alerts: PriceAlertRepository
    tax: TaxRepository
    concentration: ConcentrationRepository
    rebalance: RebalanceRepository
    two_factor: TwoFactorRepository
    portfolios: PortfolioRepository
    profiles: AssetProfileRepository
    aliases: TickerAliasRepository
    groups: AssetGroupRepository
    notes: BrokerageNoteRepository
    lending: LendingRepository
    asset_goals: AssetGoalRepository
    contribution_plans: ContributionPlanRepository
    dollar_conversions: DollarConversionRepository
    shares: ShareRepository
    passkeys: PasskeyRepository
    phones: PhoneRepository
    reasons: PurchaseReasonRepository
    fgts: FgtsRepository
    rights: SubscriptionRightsRepository


def _notes_export(notes: BrokerageNoteRepository, user_id: uuid.UUID) -> list[JsonValue]:
    changed = fees_by_note(notes, user_id)
    return [
        {
            "portfolio_id": str(row.portfolio_id),
            "number": row.number,
            "trade_date": row.trade_date.isoformat(),
            "settlement_date": row.settlement_date.isoformat(),
            "costs": str(row.costs),
            "withheld": str(row.withheld),
            "file_name": row.file_name,
            "file_sha256": row.file_sha256,
            "left_out": row.left_out,
            "rights_left_out": row.rights_left_out,
            "created_at": row.created_at.isoformat(),
            "trades": [
                {
                    "trade_id": str(fee.trade_id),
                    "previous_fees": str(fee.previous_fees),
                    "applied_fees": str(fee.applied_fees),
                    "previous_date": fee.previous_date.isoformat(),
                    "applied_date": fee.applied_date.isoformat(),
                    "previous_is_settlement": fee.previous_is_settlement,
                    "withheld": None if fee.withheld is None else str(fee.withheld),
                    "is_created": fee.is_created,
                    **_adjusted(fee),
                }
                for fee in changed.get(row.id, [])
            ],
        }
        for row, _count in notes.list_notes(user_id)
    ]


def _adjusted(fee: BrokerageNoteFeeRow) -> dict[str, JsonValue]:
    """A quantidade e o preço que a nota corrigiu (nulos quando ela não os mudou)."""
    values = {
        "previous_quantity": fee.previous_quantity,
        "applied_quantity": fee.applied_quantity,
        "previous_price": fee.previous_price,
        "applied_price": fee.applied_price,
    }
    return {name: None if value is None else str(value) for name, value in values.items()}


def _lending_export(lending: LendingRepository, user_id: uuid.UUID) -> list[JsonValue]:
    return [
        {
            "note_number": row.note_number,
            "lender": row.lender,
            "ticker": row.ticker,
            "quantity_original": row.quantity_original,
            "quantity_settled": row.quantity_settled,
            "quantity_open": row.quantity_open,
            "file_name": row.file_name,
            "file_sha256": row.file_sha256,
            "opened_on": row.opened_on.isoformat(),
            "due_on": row.due_on.isoformat(),
            "settled_on": row.settled_on.isoformat(),
            "created_at": row.created_at.isoformat(),
            "portfolio_id": str(row.portfolio_id),
            "contract_value": str(row.contract_value),
            "settlement_value": str(row.settlement_value),
            "gross": str(row.gross),
            "emoluments": str(row.emoluments),
            "withheld": str(row.withheld),
            "execution": str(row.execution),
            "clearing": str(row.clearing),
            "broker_tax": str(row.broker_tax),
            "net": str(row.net),
            "rate": _plain(row.rate),
        }
        for row in lending.list_rows(user_id)
    ]


def _shares_export(shares: ShareRepository, user_id: uuid.UUID) -> dict[str, JsonValue]:
    return {
        "shares_given": [
            {
                "portfolio_id": str(entry.row.portfolio_id),
                "viewer_email": entry.email,
                "allow_quotes": entry.row.allow_quotes,
                "allow_finance": entry.row.allow_finance,
                "allow_report": entry.row.allow_report,
                "created_at": entry.row.created_at.isoformat(),
                "last_viewed_at": None
                if entry.row.last_viewed_at is None
                else entry.row.last_viewed_at.isoformat(),
            }
            for entry in shares.given(user_id)
        ],
        "shares_received": [
            {
                "owner_email": entry.email,
                "portfolio_name": entry.portfolio_name,
                "created_at": entry.row.created_at.isoformat(),
            }
            for entry in shares.received(user_id)
        ],
    }


def export_data(
    data: AccountData, *, user_id: uuid.UUID, current_token: str, now: datetime
) -> dict[str, JsonValue]:
    """Tudo o que é do usuário, legível por máquina (LGPD art. 18, V).

    Nunca inclui hash de senha nem hash de token de sessão. A `dedupe_key` das linhas
    não sai; só as chaves dos estimados excluídos (v11) e das linhas de arquivo
    excluídas (v14), como `key`: são o próprio dado da pessoa (o que ela excluiu).
    Valores como string decimal, como no resto da API. v8: lista as carteiras e marca
    cada linha de dado por carteira com `portfolio_id` (os repositórios chegam aqui com
    a pessoa inteira, `portfolio_id=None`).
    """
    user = data.users.get(user_id)
    if user is None:  # pragma: no cover - a sessão já garantiu que a conta existe
        raise DomainError("Conta não encontrada.")
    current_hash = hash_token(current_token)
    sessions, ledger = data.sessions, data.ledger
    custom_of = data.assets.assigned_custom(user_id)
    return {
        **_core_export(user.email, user.created_at, current_hash, sessions, ledger, user_id, now),
        "portfolios": [
            {
                "id": str(row.id),
                "name": row.name,
                "is_main": row.is_main,
                "exterior_target_pct": (
                    _plain(row.exterior_target_pct) if row.exterior_target_pct is not None else None
                ),
                "created_at": row.created_at.isoformat(),
            }
            for row in data.portfolios.list_rows(user_id)
        ],
        "income_events": [
            {
                "id": str(row.id),
                "portfolio_id": str(row.portfolio_id),
                "import_id": str(row.import_id) if row.import_id else None,
                "pay_date": row.pay_date.isoformat(),
                "ex_date": row.ex_date.isoformat() if row.ex_date else None,
                "ticker": row.ticker,
                "ticker_before": row.ticker_before,
                "kind": row.kind,
                "amount": str(row.amount),
                "quantity": _plain(row.quantity) if row.quantity is not None else None,
                "per_share": _plain(row.per_share) if row.per_share is not None else None,
                "currency": row.currency,
                "origin": row.origin,
                "gross_amount": str(row.gross_amount) if row.gross_amount is not None else None,
                "reimbursement": row.reimbursement,
                "edited_at": row.edited_at.isoformat() if row.edited_at else None,
                "created_at": row.created_at.isoformat(),
            }
            for row in data.income.list_rows(user_id)
        ],
        "income_auto_dismissals": [
            {
                "portfolio_id": str(row.portfolio_id),
                "key": row.dedupe_key,
                "created_at": row.created_at.isoformat(),
            }
            for row in data.income.list_dismissed(user_id)
        ],
        "issue_confirmations": [
            {
                "portfolio_id": str(row.portfolio_id),
                "kind": row.kind,
                "ref_id": str(row.ref_id),
                "fingerprint": row.fingerprint,
                "created_at": row.created_at.isoformat(),
            }
            for row in data.ledger.confirmation_rows(user_id)
        ],
        "income_announcements": [
            {
                "portfolio_id": str(row.portfolio_id),
                "ticker": row.ticker,
                "kind": row.kind,
                "rate": _plain(row.rate),
                "com_date": row.com_date.isoformat(),
                "pay_date": row.pay_date.isoformat(),
                "approved_on": row.approved_on.isoformat() if row.approved_on else None,
                "created_at": row.created_at.isoformat(),
            }
            for row in data.income.list_announcements(user_id)
        ],
        "jcp_approvals": [
            {"ticker": ticker, "pay_date": pay.isoformat(), "approved_on": approved.isoformat()}
            for (ticker, pay), approved in data.income.jcp_approvals(user_id).items()
        ],
        "brokerage_notes": _notes_export(data.notes, user_id),
        "lending_settlements": _lending_export(data.lending, user_id),
        "import_exclusions": [
            {
                "portfolio_id": str(row.portfolio_id),
                "kind": row.kind,
                "key": row.dedupe_key,
                "created_at": row.created_at.isoformat(),
            }
            for row in data.ledger.list_exclusions(user_id)
        ],
        "asset_profiles": [
            {
                "ticker": row.ticker,
                "sector": row.sector,
                "segment": row.segment,
                "category": row.category,
                "manager": row.manager,
                "administrator": row.administrator,
                "region": row.region,
                "cnpj": row.cnpj,
                "legal_name": row.legal_name,
                "notes": row.notes,
                "annual_fee_pct": str(row.annual_fee_pct)
                if row.annual_fee_pct is not None
                else None,
            }
            for row in data.profiles.list_rows(user_id).values()
        ],
        "ticker_aliases": [
            {"old": row.old_ticker, "new": row.new_ticker}
            for row in data.aliases.list_rows(user_id)
        ],
        "asset_groups": [
            {"ticker": ticker, "parent": parent}
            for ticker, parent in sorted(data.groups.mapping(user_id).items())
        ],
        "note_titles": [
            {"title": title, "ticker": ticker}
            for title, ticker in sorted(data.notes.title_tickers(user_id).items())
        ],
        "asset_classes": [
            {
                "ticker": ticker,
                "asset_class": asset_class,
                "custom_class_id": _optional_id(custom_of.get(ticker)),
            }
            for ticker, asset_class in sorted(data.assets.classes(user_id).items())
        ],
        "custom_classes": [
            {
                "id": str(row.id),
                "name": row.name,
                "currency": row.currency,
                "base_class": row.base_class,
            }
            for row in data.assets.custom_rows(user_id)
        ],
        "custom_class_targets": [
            {
                "portfolio_id": str(row.portfolio_id),
                "custom_class_id": str(row.custom_class_id),
                "target_pct": str(row.target_pct),
            }
            for row in data.allocation.custom_target_rows(user_id)
        ],
        "allocation_targets": [
            {
                "portfolio_id": str(row.portfolio_id),
                "currency": row.currency,
                "asset_class": row.asset_class,
                "target_pct": str(row.target_pct),
            }
            for row in data.allocation.list_rows(user_id)
        ],
        "activity": [
            {"action": row.action, "detail": row.detail, "created_at": row.created_at.isoformat()}
            for row in data.audit.iter_all(user_id)
        ],
        **_holdings_export(data, user_id),
    }


def _limits_export(data: AccountData, user_id: uuid.UUID) -> dict[str, JsonValue]:
    asset_pct, class_pct = data.concentration.get(user_id)
    return {
        "asset_pct": _plain(asset_pct) if asset_pct is not None else None,
        "class_pct": _plain(class_pct) if class_pct is not None else None,
    }


def _rebalance_export(data: AccountData, user_id: uuid.UUID) -> dict[str, JsonValue]:
    found = data.rebalance.get(user_id)
    return {
        "distance_points": (
            _plain(found.distance_points) if found.distance_points is not None else None
        ),
        "every_months": found.every_months,
        "reviewed_on": found.reviewed_on.isoformat() if found.reviewed_on else None,
    }


def _holdings_export(data: AccountData, user_id: uuid.UUID) -> dict[str, JsonValue]:
    return {
        "corporate_events": [
            {
                "id": str(row.id),
                "portfolio_id": str(row.portfolio_id),
                "import_id": str(row.import_id) if row.import_id else None,
                "event_date": row.event_date.isoformat(),
                "ticker": row.ticker,
                "ticker_before": row.ticker_before,
                "kind": row.kind,
                "quantity": _plain(row.quantity),
                "unit_cost": _plain(row.unit_cost) if row.unit_cost is not None else None,
                "currency": row.currency,
                "typed_quantity": _plain(row.typed_quantity)
                if row.typed_quantity is not None
                else None,
                "created_at": row.created_at.isoformat(),
            }
            for row in data.events.list_rows(user_id)
        ],
        "holdings": [
            {
                "id": str(row.id),
                "portfolio_id": str(row.portfolio_id),
                "name": row.name,
                "asset_class": row.asset_class,
                "currency": row.currency,
                "institution": row.institution,
                "is_emergency_reserve": row.is_emergency_reserve,
                "maturity_date": row.maturity_date.isoformat() if row.maturity_date else None,
                "rate_label": row.rate_label,
                "is_box": row.is_box,
                "description": row.description,
                "index_kind": row.index_kind,
                "index_rate": None if row.index_rate is None else str(row.index_rate),
                "treasury_bond": row.treasury_bond,
                "treasury_quantity": (
                    None if row.treasury_quantity is None else str(row.treasury_quantity)
                ),
                "tax_regime": row.tax_regime,
                "pension_plan": row.pension_plan,
                "pension_regime": row.pension_regime,
                "fund_cnpj": row.fund_cnpj,
                "fund_quotas": None if row.fund_quotas is None else _plain(row.fund_quotas),
                "custom_class_id": _optional_id(row.custom_class_id),
                "imported": row.source_ref is not None,
                "created_at": row.created_at.isoformat(),
            }
            for row in data.holdings.list_rows(user_id)
        ],
        "holding_entries": [
            {
                "id": str(row.id),
                "portfolio_id": str(row.portfolio_id),
                "holding_id": str(row.holding_id),
                "import_id": str(row.import_id) if row.import_id else None,
                "entry_date": row.entry_date.isoformat(),
                "kind": row.kind,
                "amount": str(row.amount),
                "created_at": row.created_at.isoformat(),
            }
            for row in data.holdings.entry_rows(user_id)
        ],
        "subscription_rights": [
            {
                "id": str(row.id),
                "portfolio_id": str(row.portfolio_id),
                "import_id": str(row.import_id),
                "move_date": row.move_date.isoformat(),
                "ticker": row.ticker,
                "kind": row.kind,
                "quantity": str(row.quantity),
                "unit_price": None if row.unit_price is None else str(row.unit_price),
                "created_at": row.created_at.isoformat(),
            }
            for row in data.rights.list_rows(user_id)
        ],
        "loan_exits": [
            {
                "id": str(row.id),
                "portfolio_id": str(row.portfolio_id),
                "import_id": str(row.import_id),
                "exit_date": row.exit_date.isoformat(),
                "ticker": row.ticker,
                "quantity": str(row.quantity),
                "created_at": row.created_at.isoformat(),
            }
            for row in data.ledger.loan_exit_rows(user_id)
        ],
        "financial_goals": [
            {
                "kind": row.kind,
                "target": str(row.target),
                "target_month": None
                if row.target_month is None
                else row.target_month.isoformat()[:7],
            }
            for row in data.reserve.financial_goals(user_id)
        ],
        "objectives": [
            {
                "name": row.name,
                "target": str(row.target),
                "saved": str(row.saved),
                "target_month": None
                if row.target_month is None
                else row.target_month.isoformat()[:7],
                "account_id": str(row.account_id) if row.account_id else None,
                "holding_id": str(row.holding_id) if row.holding_id else None,
                "follows": row.follows,
                "ticker": row.ticker,
                "category_id": str(row.category_id) if row.category_id else None,
            }
            for row in data.reserve.objectives(user_id)
        ],
        "simulator_scenarios": [
            {"name": row.name, "inputs": cast("JsonValue", row.inputs)}
            for row in data.reserve.scenarios(user_id)
        ],
        "reserve_goals": [
            {"currency": row.currency, "monthly_cost": str(row.monthly_cost), "months": row.months}
            for row in data.reserve.goals(user_id)
        ],
        "asset_settings": [
            {
                "portfolio_id": str(row.portfolio_id),
                "ticker": row.ticker,
                "currency": row.currency,
                "ceiling_price": _plain(row.ceiling_price)
                if row.ceiling_price is not None
                else None,
                "target_class": row.target_class,
                "target_custom_class_id": _optional_id(row.target_custom_class_id),
                "target_pct": str(row.target_pct) if row.target_pct is not None else None,
            }
            for row in data.asset_settings.list_rows(user_id)
        ],
        "asset_goals": [
            {
                "portfolio_id": str(row.portfolio_id),
                "ticker": row.ticker,
                "currency": row.currency,
                "kind": row.kind,
                "target": _plain(row.target),
            }
            for row in data.asset_goals.list_rows(user_id)
        ],
        "dollar_conversions": [
            {
                "portfolio_id": str(row.portfolio_id),
                "converted_on": row.converted_on.isoformat(),
                "side": row.side,
                "brl": str(row.brl),
                "usd": str(row.usd),
                "iof": str(row.iof),
                "fee": str(row.fee),
                "institution": row.institution,
                "entry_id": str(row.entry_id) if row.entry_id else None,
            }
            for row in data.dollar_conversions.list_rows(user_id)
        ],
        "contribution_plans": [
            {
                "portfolio_id": str(row.portfolio_id),
                "currency": row.currency,
                "start_month": row.start_month.strftime("%Y-%m"),
                "monthly_amount": str(row.monthly_amount),
            }
            for row in data.contribution_plans.list_rows(user_id)
        ],
        **_shares_export(data.shares, user_id),
        "watchlist": [
            {
                "ticker": row.ticker,
                "currency": row.currency,
                "ceiling_price": _plain(row.ceiling_price)
                if row.ceiling_price is not None
                else None,
                "max_price_to_book": _plain(row.max_price_to_book)
                if row.max_price_to_book is not None
                else None,
                "priority": row.priority,
                "note": row.note,
            }
            for row in data.watchlist.list_rows(user_id)
        ],
        "notice_marks": [
            {
                "key": row.key,
                "code": row.code,
                "status": row.status,
                "kind": row.kind,
                "title": row.title,
                "url": row.url,
                "day": row.day.isoformat(),
                "event_day": row.event_day.isoformat() if row.event_day else None,
            }
            for row in data.notices.list_rows(user_id)
        ],
        "two_factor": {
            "enabled": (totp := data.two_factor.get(user_id)) is not None
            and totp.enabled_at is not None,
        },
        # Só o que a pessoa vê na tela; a chave pública e o id da credencial ficam de fora.
        "passkeys": [
            {
                "name": row.name,
                "created_at": row.created_at.isoformat(),
                "last_used_at": row.last_used_at.isoformat() if row.last_used_at else None,
                "backed_up": row.backed_up,
            }
            for row in data.passkeys.list_for(user_id)
        ],
        # O endereço do aparelho fica de fora: quem o tem pode tentar mandar avisos a ele.
        "phone_notice_details": (user := data.users.get(user_id)) is not None
        and user.notice_details,
        "dollar_below": None
        if user is None or user.dollar_below is None
        else str(user.dollar_below),
        "price_alerts": [
            {
                "ticker": row.ticker,
                "currency": row.currency,
                "direction": row.direction,
                "price": _plain(row.price),
            }
            for row in data.price_alerts.list_for(user_id)
        ],
        "basket_prices": [
            {
                "item": row.item,
                "on_date": row.on_date.isoformat(),
                "price": _plain(row.price),
                "quantity": _plain(row.quantity),
            }
            for row in data.basket.list_for(user_id)
        ],
        "fgts": [
            {
                "employer": row.employer,
                "on_date": row.on_date.isoformat(),
                "balance": str(row.balance),
            }
            for row in data.fgts.list_for(user_id)
        ],
        "phone_devices": [
            {"label": row.label, "prices": row.prices, "created_at": row.created_at.isoformat()}
            for row in data.phones.list_for(user_id)
        ],
        "purchase_reasons": [
            {
                "ticker": row.ticker,
                "bought_on": row.bought_on.isoformat(),
                "reason": row.reason,
                "reread_on": row.reread_on.isoformat(),
                "action": row.action,
                "state": row.state,
                "wait_until": row.wait_until.isoformat() if row.wait_until else None,
                "exit_rule": row.exit_rule,
                "verdict": row.verdict,
                "lesson": row.lesson,
                "reviewed_on": row.reviewed_on.isoformat() if row.reviewed_on else None,
            }
            for row in data.reasons.list_for(user_id)
        ],
        "tax_opening_losses": [
            {"pool": row.pool, "amount": str(row.amount)} for row in data.tax.list_rows(user_id)
        ],
        "concentration_limits": _limits_export(data, user_id),
        "rebalance_reminder": _rebalance_export(data, user_id),
        "darf_payments": [
            {
                "month": row.period.strftime("%Y-%m"),
                "paid_on": row.paid_on.isoformat(),
                "principal": str(row.principal),
                "fine": str(row.fine),
                "interest": str(row.interest),
                "currency": row.currency,
            }
            for row in data.tax.payments(user_id).values()
        ],
    }


def _core_export(  # noqa: PLR0917 - partes já carregadas pela exportação
    email: str,
    created_at: datetime,
    current_hash: str,
    sessions: SessionRepository,
    ledger: LedgerRepository,
    user_id: uuid.UUID,
    now: datetime,
) -> dict[str, JsonValue]:
    return {
        "format": EXPORT_FORMAT,
        "version": EXPORT_VERSION,
        "exported_at": now.isoformat(),
        "account": {"email": email, "created_at": created_at.isoformat()},
        "sessions": [
            {
                "created_at": row.created_at.isoformat(),
                "last_seen_at": row.last_seen_at.isoformat(),
                "expires_at": row.expires_at.isoformat(),
                "device": row.device,
                "current": row.token_hash == current_hash,
            }
            for row in sessions.list_active(user_id, now)
        ],
        "imports": [
            {
                "id": str(row.id),
                "portfolio_id": str(row.portfolio_id),
                "source": row.source,
                "file_name": row.file_name,
                "file_sha256": row.file_sha256,
                "trades_read": row.trades_read,
                "trades_inserted": row.trades_inserted,
                "created_at": row.created_at.isoformat(),
            }
            for row in ledger.list_imports(user_id)
        ],
        "trades": [
            {
                "id": str(row.id),
                "portfolio_id": str(row.portfolio_id),
                "import_id": str(row.import_id) if row.import_id else None,
                "trade_date": row.trade_date.isoformat(),
                "ticker": row.ticker,
                "ticker_before": row.ticker_before,
                "side": row.side,
                "quantity": _plain(row.quantity),
                "unit_price": _plain(row.unit_price),
                "fees": str(row.fees),
                "currency": row.currency,
                "is_settlement_date": row.is_settlement_date,
                "institution": row.institution,
                "is_shortfall_accepted": row.is_shortfall_accepted,
                "edited_at": row.edited_at.isoformat() if row.edited_at else None,
                "created_at": row.created_at.isoformat(),
            }
            for row in ledger.list_trade_rows(user_id)
        ],
    }


def verify_current_password(users: UserRepository, user_id: uuid.UUID, password: str) -> None:
    """Senha pedida de novo: só o cookie (que pode ter sido roubado) não basta."""
    user = users.get(user_id)
    if user is None or not verify_password(user.password_hash, password):
        raise WrongPasswordError("Senha incorreta.")


def revoke_other_sessions(
    users: UserRepository,
    sessions: SessionRepository,
    *,
    user_id: uuid.UUID,
    current_token: str,
    password: str,
    now: datetime,
) -> int:
    """Encerra as sessões dos outros aparelhos; a atual continua. Devolve quantas caíram.

    Exige a senha: com só o cookie, um invasor poderia derrubar o dono em loop.
    """
    verify_current_password(users, user_id, password)
    return revoke_sessions_except(sessions, user_id, current_token, now)


def revoke_one_session(
    users: UserRepository,
    sessions: SessionRepository,
    *,
    user_id: uuid.UUID,
    session_id: uuid.UUID,
    current_token: str,
    password: str,
) -> bool:
    """Encerra um aparelho da lista, com a senha. `False`: não é da pessoa, já saiu ou é a
    sessão atual (para esta existe "Sair")."""
    verify_current_password(users, user_id, password)
    return sessions.remove_one(user_id, session_id, keep_hash=hash_token(current_token))


def revoke_sessions_except(
    sessions: SessionRepository, user_id: uuid.UUID, current_token: str, now: datetime
) -> int:
    """Encerra as outras sessões (sem pedir a senha: quem chama já conferiu algo forte)."""
    sessions.remove_expired(now)  # a contagem mostra só aparelhos que ainda tinham acesso
    return sessions.remove_all_except(user_id, hash_token(current_token))


def check_delete_confirmation(confirmation: str) -> None:
    if confirmation != DELETE_CONFIRMATION:
        raise ConfirmationMismatchError(f"Digite {DELETE_CONFIRMATION} para confirmar.")


def delete_account(
    users: UserRepository,
    ledger: LedgerRepository,
    *,
    user_id: uuid.UUID,
    password: str,
    confirmation: str,
) -> None:
    """Apaga a conta e tudo o que é dela (LGPD art. 18, VI), após senha e confirmação."""
    check_delete_confirmation(confirmation)
    verify_current_password(users, user_id, password)
    # Espera importações/exclusões em andamento do mesmo usuário (evita FK quebrada → 500).
    ledger.lock_user(user_id)
    users.delete(user_id)
