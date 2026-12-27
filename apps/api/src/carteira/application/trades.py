"""Lançamentos avulsos: listar o extrato e criar, editar ou excluir compras e vendas.

- Editar e excluir valem para todos. A correção é no lugar (o id não muda); a do arquivo
  mantém importação e chave, com `edited_at`, e a exclusão dele deixa a chave
  lembrada, então reimportar não traz de volta a versão errada nem a excluída. Desfazer
  a importação apaga também as linhas corrigidas.
- Toda mudança trava o usuário (como a importação) e revalida os ativos tocados
  (o novo e o antigo; os ativos não interferem entre si): se uma venda posterior ficar maior
  que a posição, o erro sobe e nada é gravado. Com `accept_shortfall` (a pessoa viu o aviso e
  quis lançar assim mesmo), a venda fica marcada e a central de inconsistências cobra a
  compra que falta. A marca é a escolha dela para aquele ativo, não o estado: editar a venda
  ou apagar de novo a compra que faltava não pede outra confirmação (o aviso volta), mas
  trocar o ativo da venda pede.
- Corretora (`institution`): texto livre curto, sem número de conta (PII); não identifica o
  negócio nem entra em conta nenhuma. `set_broker` põe a mesma em vários de uma vez.
- Auditoria: ação + ticker e tipo (sem valores).
"""

import uuid
from collections.abc import Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime

from carteira.adapters.persistence.models import TradeRow
from carteira.adapters.persistence.repositories import (
    AuditRepository,
    LedgerRepository,
    to_trade,
)
from carteira.application.asset_settings import forget_orphans
from carteira.application.dedupe import first_free_key, free_keys, trade_fields
from carteira.application.holdings import clean_text
from carteira.application.limits import (
    MAX_IMPORT_EXCLUSIONS_PER_USER,
    MAX_TRADES_PER_USER,
    check_trade_ranges,
    require_room,
)
from carteira.application.revalidate import revalidate
from carteira.application.ticker_aliases import renamed
from carteira.core import plural
from carteira.domain.brokers import has_account_number, typed_broker
from carteira.domain.errors import DomainError, InvalidTransactionError
from carteira.domain.ledger import Trade, TradeSide
from carteira.domain.money import Money
from carteira.domain.portfolio.issues import is_loan_return, is_round_trip
from carteira.domain.ticker_alias import resolve

MAX_BROKER = 80
_SIDE_LABEL = {TradeSide.BUY: "compra", TradeSide.SELL: "venda"}


class TradeNotFoundError(DomainError):
    """Lançamento inexistente ou de outro usuário."""


class TradeInUseError(DomainError):
    """Excluir deixaria uma venda posterior maior que a posição."""


@dataclass(frozen=True, slots=True)
class TradeView:
    id: uuid.UUID
    trade: Trade
    import_id: uuid.UUID | None
    import_file_name: str | None
    created_at: datetime
    edited_at: datetime | None = None  # linha do arquivo corrigida pela pessoa
    is_settlement_date: bool = False  # data da liquidação (extrato), não do pregão

    @property
    def total(self) -> Money:
        """Compra: o que saiu (com custos). Venda: o que entrou (líquido de custos)."""
        if self.trade.side is TradeSide.BUY:
            return self.trade.gross_value + self.trade.fees
        return self.trade.gross_value - self.trade.fees


def list_trades(repo: LedgerRepository, user_id: uuid.UUID) -> list[TradeView]:
    names = {row.id: row.file_name for row in repo.list_imports(user_id)}
    views = [
        TradeView(
            id=row.id,
            trade=to_trade(row),
            import_id=row.import_id,
            import_file_name=names.get(row.import_id) if row.import_id else None,
            created_at=row.created_at,
            edited_at=row.edited_at,
            is_settlement_date=row.is_settlement_date,
        )
        for row in repo.list_trade_rows(user_id)
    ]
    # Extrato: mais recente primeiro.
    return sorted(views, key=lambda v: (v.trade.trade_date, v.created_at), reverse=True)


def _insert(repo: LedgerRepository, user_id: uuid.UUID, trade: Trade) -> uuid.UUID:
    key = first_free_key(trade_fields(trade), lambda keys: repo.existing_keys(user_id, keys))
    return repo.add_trade(user_id, trade, key)


def _summary(trade: Trade) -> str:
    return f"{trade.ticker} {_SIDE_LABEL[trade.side]} em {trade.trade_date:%d/%m/%Y}"


def _revalidate(
    repo: LedgerRepository, user_id: uuid.UUID, *codes: str, accept_shortfall: bool = False
) -> None:
    """Refaz só os ativos tocados: os ativos não interferem entre si, então reler o ledger
    inteiro a cada escrita só custava mais com o histórico crescendo. Erro desfaz tudo."""
    revalidate(repo, user_id, codes, accept_shortfall=accept_shortfall)


def clean_broker(raw: str | None) -> str | None:
    """O nome da corretora digitado, limpo; recusa agência, conta, CPF e números longos."""
    text = clean_text(raw or "", "Corretora", MAX_BROKER)
    if has_account_number(text):
        raise InvalidTransactionError(
            "Escreva só o nome da corretora, sem número de conta, agência ou CPF."
        )
    return typed_broker(text) or None


def create_trade(
    repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    trade: Trade,
    *,
    accept_shortfall: bool = False,
) -> uuid.UUID:
    check_trade_ranges([trade])
    trade = replace(trade, institution=clean_broker(trade.institution))
    repo.lock_user(user_id)
    require_room(repo.count_trades(user_id), 1, MAX_TRADES_PER_USER)
    trade_id = _insert(repo, user_id, trade)
    repo.reapply_aliases(user_id, {trade.ticker})  # código antigo vira o de hoje (ADR 0013)
    _revalidate(repo, user_id, trade.ticker, accept_shortfall=accept_shortfall)
    audit.record(user_id, "trade.created", _summary(trade))
    return trade_id


def _row_or_raise(repo: LedgerRepository, user_id: uuid.UUID, trade_id: uuid.UUID) -> TradeRow:
    row = repo.get_trade(user_id, trade_id)
    if row is None:
        raise TradeNotFoundError("Lançamento não encontrado.")
    return row


def _original(row: TradeRow, trade: Trade, mapping: Mapping[str, str]) -> Trade:
    """O lançamento com o código original da linha quando o código digitado é do mesmo
    papel (troca de código, ADR 0013); outro código vale como digitado."""
    if resolve(mapping, trade.ticker) != row.ticker:
        return trade
    return replace(trade, ticker=row.ticker_before or row.ticker)


def _still_accepted(row: TradeRow, trade: Trade, mapping: Mapping[str, str]) -> Trade:
    """A venda aceita maior que a posição segue aceita depois de editada, no mesmo ativo;
    compra nunca é."""
    same = resolve(mapping, trade.ticker) == row.ticker
    accepted = row.is_shortfall_accepted and same and trade.side is TradeSide.SELL
    return replace(trade, accepts_shortfall=accepted)


def _same_operation(row: TradeRow, trade: Trade) -> bool:
    """Só o que não identifica o negócio mudou (as taxas, a corretora)? `trade` vem com o
    código original."""
    before = (
        row.trade_date,
        row.ticker_before or row.ticker,
        row.side,
        row.quantity,
        row.unit_price,
        row.currency,
    )
    return before == (
        trade.trade_date,
        trade.ticker,
        trade.side.value,
        trade.quantity,
        trade.unit_price.amount,
        trade.unit_price.currency.value,
    )


def _origin_label(row: TradeRow) -> str:
    return " (arquivo)" if row.import_id is not None else ""


def change_rows(
    repo: LedgerRepository,
    user_id: uuid.UUID,
    edits: Sequence[tuple[TradeRow, Trade]],
) -> list[Trade]:
    """Grava correções em linhas já travadas; quem chama reaplica os códigos e revalida.

    Manual: a chave sai dos campos novos, então importar depois o mesmo negócio não
    duplica. As chaves antigas do lote são soltas antes: em "10 vira 20" e "20 vira 30",
    a de 20 fica com a primeira chave, como se sempre tivesse sido assim. Do arquivo: a
    chave fica; reimportar não traz a versão do arquivo de volta. Devolve os lançamentos
    com o código original de cada linha.
    """
    mapping = repo.ticker_aliases(user_id)
    rows = [
        (row, _original(row, _still_accepted(row, trade, mapping), mapping)) for row, trade in edits
    ]
    changed = [row.id for row, trade in rows if not _same_operation(row, trade)]
    manual = [(row, trade) for row, trade in rows if row.import_id is None]
    repo.release_keys(user_id, [row for row, _ in manual])
    keys = free_keys(
        [trade_fields(trade) for _, trade in manual], lambda k: repo.existing_keys(user_id, k)
    )
    new_key = {row.id: key for (row, _), key in zip(manual, keys, strict=True)}
    repo.edit_trades(user_id, [(row, trade, new_key.get(row.id)) for row, trade in rows])
    repo.forget_withholding(user_id, changed)
    return [trade for _, trade in rows]


def update_trade(
    repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    trade_id: uuid.UUID,
    trade: Trade,
    *,
    accept_shortfall: bool = False,
    keep_broker: bool = False,
) -> uuid.UUID:
    """Corrige um lançamento no lugar (o id não muda: a planilha exportada antes continua
    valendo). Ver `change_rows` para a chave. `keep_broker`: quem chamou não falou da
    corretora, então a salva fica."""
    check_trade_ranges([trade])
    typed = clean_broker(trade.institution)
    repo.lock_user(user_id)
    row = _row_or_raise(repo, user_id, trade_id)
    trade = replace(trade, institution=row.institution if keep_broker else typed)
    old_code = row.ticker  # a edição no lugar atualiza `row`: guarda o código de antes
    [trade] = change_rows(repo, user_id, [(row, trade)])
    repo.reapply_aliases(user_id, {trade.ticker})
    _revalidate(repo, user_id, old_code, trade.ticker, accept_shortfall=accept_shortfall)
    forget_orphans(repo, audit, user_id)  # o código do ativo pode ter mudado
    [today] = renamed([trade], repo.ticker_aliases(user_id))
    audit.record(user_id, "trade.updated", _summary(today) + _origin_label(row))
    return row.id


def set_broker(
    repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    trade_ids: Collection[uuid.UUID],
    broker: str | None,
) -> int:
    """A mesma corretora (ou nenhuma) em vários lançamentos. Um id que não é desta carteira
    da pessoa desfaz tudo (404): nunca grava pela metade."""
    name = clean_broker(broker)
    wanted = set(trade_ids)
    repo.lock_user(user_id)
    changed = repo.set_institution(user_id, wanted, name)
    if changed != len(wanted):
        raise TradeNotFoundError("Lançamento não encontrado.")
    audit.record(user_id, "trade.broker_set", f"corretora de {plural.count(changed, 'lançamento')}")
    return changed


def delete_trade(
    repo: LedgerRepository, audit: AuditRepository, user_id: uuid.UUID, trade_id: uuid.UUID
) -> None:
    """Exclui um lançamento. O do arquivo deixa a chave lembrada: importar de novo, ou
    outro arquivo com a mesma linha, não o traz de volta."""
    repo.lock_user(user_id)
    row = _row_or_raise(repo, user_id, trade_id)
    summary = f"{row.ticker} {_SIDE_LABEL[TradeSide(row.side)]} em {row.trade_date:%d/%m/%Y}"
    repo.keep_deleted(user_id, "trade", [row])
    if row.import_id is None:
        repo.delete_trade(user_id, trade_id)
    else:
        require_room(repo.count_exclusions(user_id), 1, MAX_IMPORT_EXCLUSIONS_PER_USER)
        repo.exclude_trade(user_id, row)
    try:
        _revalidate(repo, user_id, row.ticker)
    except DomainError:
        raise TradeInUseError(
            "Não dá para excluir: vendas posteriores dependem deste lançamento."
        ) from None
    forget_orphans(repo, audit, user_id)
    audit.record(user_id, "trade.deleted", summary + _origin_label(row))


def drop_loan(
    repo: LedgerRepository,
    audit: AuditRepository,
    user_id: uuid.UUID,
    sale_id: uuid.UUID | None,
    purchase_id: uuid.UUID,
) -> None:
    """A pessoa confirmou que eram ações emprestadas indo e voltando: a venda e a compra saem
    juntas, com as chaves lembradas e uma cópia na lixeira (tirar uma só deixaria a posição
    errada). Sem `sale_id`, a saída veio sem preço no extrato e só a compra sai."""
    repo.lock_user(user_id)
    purchase_row = _row_or_raise(repo, user_id, purchase_id)
    purchase = to_trade(purchase_row)
    if sale_id is None:
        rows = [purchase_row]
        exits = repo.list_loan_exits(user_id)
        out_on = min((o.day for o in exits if is_loan_return(o, purchase)), default=None)
    else:
        sale_row = _row_or_raise(repo, user_id, sale_id)
        rows, sale = [sale_row, purchase_row], to_trade(sale_row)
        out_on = sale.trade_date if is_round_trip(sale, purchase) else None
    if out_on is None or any(row.import_id is None for row in rows):
        raise InvalidTransactionError("Isto não é ida e volta de um empréstimo.")
    ticker = purchase.ticker
    require_room(repo.count_exclusions(user_id), len(rows), MAX_IMPORT_EXCLUSIONS_PER_USER)
    repo.keep_deleted(user_id, "trade", rows)
    for row in rows:
        repo.exclude_trade(user_id, row)
    try:
        _revalidate(repo, user_id, ticker)
    except DomainError:
        raise TradeInUseError("Não dá para tirar: outra venda depende desta compra.") from None
    forget_orphans(repo, audit, user_id)
    audit.record(
        user_id,
        "trade.loan_dropped",
        f"empréstimo de {ticker} de {out_on:%d/%m/%Y} a {purchase.trade_date:%d/%m/%Y}",
    )
