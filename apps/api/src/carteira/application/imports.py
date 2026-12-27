"""Casos de uso do ledger persistido: importar arquivo, listar, desfazer e ler a carteira.

Idempotência (regra pipelines.md):
- arquivo idêntico (mesmo SHA-256) para o mesmo usuário → "já importado", nada muda;
- cada lançamento, evento, provento ou movimento tem `dedupe_key` determinística (ver
  `dedupe.py`); reenviar períodos sobrepostos só insere o que é novo;
- o mesmo negócio vindo da Movimentação (data de liquidação) e de outra fonte (data
  do pregão) é reconhecido por `reconcile.py` e entra uma vez só. O evento que a pessoa
  já lançou também (ADR 0031): passa a ser do arquivo, com a chave e a fração dele, e
  volta a ser só dela se a importação for desfeita.

Dois tipos de arquivo:
- negociações (modelo CSV, Excel de Negociação da B3): toda importação revalida o
  ledger dos ativos do arquivo (`revalidate`: os outros ativos não interferem e já
  fechavam); se ficar inconsistente (venda maior que a posição), o erro sobe
  e a transação inteira é desfeita. Desfazer a importação confere só os ativos dela;
- extrato de Movimentação da B3: compras e vendas (liquidações), eventos, proventos e
  renda fixa. Como o extrato costuma começar no meio do histórico, o que não fecha
  (venda sem compra anterior, desdobro de ativo que veio de outra corretora) é
  recusado com o motivo e o resto entra (`apply_candidates`).

Linha que a pessoa excluiu não volta sozinha; com `restore_excluded` ela pede de volta as
deste arquivo. Se o arquivo já estava importado, entram só essas, na mesma importação.

Com `since`, só o que o arquivo traz a partir dessa data entra na conta (`import_since.py`);
o que está salvo de antes não muda. O arquivo inteiro, enviado depois, traz só o que faltou.

Toda importação e exclusão fica na auditoria (nome do arquivo e contagens, sem valores).
"""

import hashlib
import re
import unicodedata
import uuid
from collections import defaultdict
from collections.abc import Callable, Collection, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from decimal import Decimal
from functools import partial

from carteira.adapters.connectors.base import FixedIncomeMovement, ParseError, ParseResult
from carteira.adapters.persistence.models import CorporateEventRow, ImportRow
from carteira.adapters.persistence.repositories import (
    NOTE_SOURCE,
    AuditRepository,
    CorporateEventRepository,
    HoldingRepository,
    IncomeRepository,
    LedgerRepository,
    SubscriptionRightsRepository,
    TickerAliasRepository,
    to_corporate_event,
)
from carteira.application.asset_settings import forget_orphans
from carteira.application.dedupe import (
    event_fields,
    first_free_key,
    holding_entry_fields,
    income_fields,
    keys_in_order,
    loan_fields,
    rights_fields,
    statement_line_fields,
    trade_fields,
)
from carteira.application.holdings import FIXED_INCOME_LINE
from carteira.application.import_since import cut_before
from carteira.application.income import drop_estimates, identify_reimbursements
from carteira.application.limits import (
    MAX_EVENTS_PER_USER,
    MAX_HOLDING_ENTRIES_PER_USER,
    MAX_HOLDINGS_PER_USER,
    MAX_INCOME_PER_USER,
    MAX_LOAN_EXITS_PER_USER,
    MAX_RIGHTS_MOVES_PER_USER,
    MAX_TRADES_PER_USER,
    check_entry_ranges,
    check_event_ranges,
    check_income_ranges,
    check_rights_ranges,
    check_trade_ranges,
    require_room,
)
from carteira.application.portfolio_preview import PortfolioPreview, parse_file
from carteira.application.reconcile import (
    EventMatch,
    SourceMatch,
    settled_duplicates,
    stated_events,
    traded_duplicates,
)
from carteira.application.revalidate import ledger_of_tickers, revalidate
from carteira.application.ticker_aliases import known_flags, known_keys, renamed
from carteira.core import plural
from carteira.domain.errors import DomainError
from carteira.domain.holdings import HoldingEntryKind
from carteira.domain.income import IncomeEvent
from carteira.domain.ledger import CorporateEvent, LedgerEntry, Trade
from carteira.domain.money import Currency
from carteira.domain.portfolio.brokers import broker_split, brokers_by_ticker
from carteira.domain.portfolio.issues import LoanExit
from carteira.domain.portfolio.position import apply_candidates, build_portfolio
from carteira.domain.portfolio.rights import RightsMove
from carteira.domain.portfolio.trading_costs import trading_costs

STATEMENT_SOURCES = frozenset({"b3_movimentacao"})


class EmptyImportError(DomainError):
    """Arquivo sem nenhum lançamento válido."""


class ImportNotFoundError(DomainError):
    """Importação inexistente ou de outro usuário."""


class ImportInUseError(DomainError):
    """Desfazer a importação deixaria o ledger inconsistente."""


@dataclass(frozen=True, slots=True)
class ImportCount:
    kind: str  # "trades", "events", "income", "fixed_income" ou "rights"
    read: int
    inserted: int


@dataclass(frozen=True, slots=True)
class ImportResult:
    import_id: uuid.UUID
    source: str
    kind: str  # "trades" (negociações) ou "statement" (extrato de Movimentação)
    file_name: str
    trades_read: int
    inserted: int
    duplicates: int
    already_imported: bool
    errors: tuple[ParseError, ...]
    rejected: tuple[ParseError, ...] = ()  # lançamentos que não fecharam (extrato)
    breakdown: tuple[ImportCount, ...] = ()
    skipped: tuple[tuple[str, int], ...] = ()
    notes: tuple[str, ...] = ()
    excluded: int = 0  # linhas do arquivo que a pessoa excluiu e seguem de fora
    since: date | None = None  # importou só a partir desta data
    older: int = 0  # linhas de antes de `since`, que ficaram de fora


@dataclass(frozen=True, slots=True)
class Repositories:
    ledger: LedgerRepository
    income: IncomeRepository
    events: CorporateEventRepository
    holdings: HoldingRepository
    audit: AuditRepository
    aliases: TickerAliasRepository
    rights: SubscriptionRightsRepository


def dedupe_keys(trades: Sequence[Trade]) -> list[str]:
    return keys_in_order(trade_fields(trade) for trade in trades)


def income_dedupe_keys(events: Sequence[IncomeEvent]) -> list[str]:
    return keys_in_order(income_fields(event) for event in events)


def rights_keys(moves: Sequence[RightsMove]) -> list[str]:
    return keys_in_order(rights_fields(move) for move in moves)


def event_dedupe_keys(events: Sequence[CorporateEvent]) -> list[str]:
    return keys_in_order(event_fields(event) for event in events)


def clean_file_name(raw: str) -> str:
    cleaned = "".join(c for c in raw if not unicodedata.category(c).startswith("C"))
    return cleaned.strip()[-255:] or "arquivo"


# 3 dígitos ou mais, mesmo com separadores (CPF 123.456.789-00, conta 12.345-6).
_DIGITS = re.compile(r"\d(?:[\s./-]?\d){2,}")


def safe_file_name(raw: str) -> str:
    """Nome do arquivo sem sequências de 3 dígitos ou mais (com ou sem separadores):
    bancos e corretoras põem o número da conta ou o CPF no nome (ex.:
    `NU_12345678_01NOV.ofx`), e ele fica em claro na lista."""
    return _DIGITS.sub("****", clean_file_name(raw))


# CPF formatado ou 8 dígitos seguidos ou mais (CPF sem pontos, conta): as datas dos
# arquivos da B3 (`negociacao-2026-12-14-10-30-15.xlsx`) têm separador e ficam.
_LONG_NUMBER = re.compile(r"\d{3}\.\d{3}\.\d{3}-\d{2}|\d{8,}")


def ledger_file_name(raw: str) -> str:
    """Nome do arquivo do ledger sem CPF nem número longo (conta), mantendo as datas.
    Mais estreito que `safe_file_name`, que apagaria as datas do nome."""
    return _LONG_NUMBER.sub("****", clean_file_name(raw))


def _total_read(parsed: ParseResult) -> int:
    return (
        len(parsed.trades)
        + len(parsed.events)
        + len(parsed.income)
        + len(parsed.fixed_income)
        + len(parsed.rights)
    )


def import_file(
    repos: Repositories,
    user_id: uuid.UUID,
    *,
    file_name: str,
    content: bytes,
    restore_excluded: bool = False,
    since: date | None = None,
) -> ImportResult:
    source, parsed = parse_file(file_name, content)
    older = 0
    if since is not None:
        parsed, older = cut_before(parsed, since)
        if older and _total_read(parsed) == 0:
            raise EmptyImportError(
                f"O arquivo não tem nada a partir de {since:%d/%m/%Y}: "
                f"{plural.count(older, 'linha é', 'linhas são')} de antes dessa data."
            )
    result = _import_parsed(
        repos,
        user_id,
        file_name,
        content,
        source,
        parsed,
        restore_excluded=restore_excluded,
        since=since,
    )
    return replace(result, since=since, older=older)


def _file_hash(content: bytes, since: date | None) -> str:
    """Hash que identifica o envio. O arquivo cortado tem o dele, separado do inteiro: um não
    trava o outro (nem depois de desfazer um dos dois) e a `dedupe_key` evita a duplicata."""
    whole = hashlib.sha256(content).hexdigest()
    if since is None:
        return whole
    return hashlib.sha256(f"{whole}|since={since.isoformat()}".encode()).hexdigest()


def _import_parsed(  # noqa: PLR0917 - etapa interna de import_file
    repos: Repositories,
    user_id: uuid.UUID,
    file_name: str,
    content: bytes,
    source: str,
    parsed: ParseResult,
    *,
    restore_excluded: bool,
    since: date | None,
) -> ImportResult:
    if source in STATEMENT_SOURCES:
        return _import_statement(
            repos,
            user_id,
            file_name,
            content,
            source,
            parsed,
            restore_excluded=restore_excluded,
            since=since,
        )
    if not parsed.trades:
        first = parsed.errors[0].message if parsed.errors else "Arquivo vazio."
        raise EmptyImportError(f"Nenhum lançamento válido no arquivo. {first}")
    check_trade_ranges(parsed.trades)
    repo = repos.ledger
    safe_name = ledger_file_name(file_name)

    repo.lock_user(user_id)
    keys = dedupe_keys(parsed.trades)
    freed = repo.include_again(user_id, "trade", keys) if restore_excluded else set()
    brokers = _fill_brokers(repos, user_id, safe_name, parsed.trades, keys)
    file_hash = _file_hash(content, since)
    existing = repo.find_import_by_hash(user_id, file_hash)
    if existing is not None and not freed:
        return _already_imported(
            existing.id,
            existing.file_name,
            source,
            "trades",
            len(parsed.trades),
            parsed,
            repo.count_excluded(user_id, "trade", keys),
            notes=_broker_notes(brokers),
        )

    # Arquivo já importado: só as linhas pedidas de volta são candidatas.
    only = None if existing is None else freed
    incoming = len(parsed.trades) if only is None else len(only)
    require_room(repo.count_trades(user_id), incoming, MAX_TRADES_PER_USER)
    # Chave e gravação pelo código do arquivo; comparação e validação pelo de hoje, e a
    # linha já gravada com outro código do mesmo papel conta como conhecida (ADR 0013).
    mapping = repos.aliases.mapping(user_id)
    known = known_flags(
        parsed.trades, trade_fields, mapping, lambda wanted: repo.existing_keys(user_id, wanted)
    )
    trades = renamed(parsed.trades, mapping)
    saved = repo.list_trades_with_source(user_id)
    match = _match_unsaved(
        lambda rows: traded_duplicates(rows, [(trade, source) for _, trade, source in saved]),
        trades,
        known,
        restoring=only is not None,
    )
    _retime(repo, user_id, trades, saved, match)
    new = [
        (trade, key)
        for index, (trade, key) in enumerate(zip(parsed.trades, keys, strict=True))
        if not known[index] and index not in match.duplicates and _wanted(key, only)
    ]
    row = existing or repo.add_import(
        user_id=user_id,
        source=source,
        file_name=safe_name,
        file_sha256=file_hash,
        trades_read=len(parsed.trades),
        trades_inserted=0,
    )
    inserted = repo.add_trades(user_id, row.id, new)
    repo.reapply_aliases(user_id, {trade.ticker for trade, _ in new})
    row.trades_inserted = inserted if existing is None else repo.count_of_import(user_id, row.id)
    brokers += _fill_matched(repo, user_id, trades, saved, match)
    # Os ativos do arquivo (novos e os que mudaram de data) fecham; erro desfaz tudo.
    revalidate(repo, user_id, {trade.ticker for trade in trades})
    repos.audit.record(
        user_id,
        _action(existing),
        f"{row.file_name}: {plural.count(inserted, 'lançamento')} "
        f"{plural.pick(inserted, 'novo', 'novos')}",
    )
    excluded = repo.count_excluded(user_id, "trade", keys)
    return ImportResult(
        import_id=row.id,
        source=source,
        kind="trades",
        file_name=row.file_name,
        trades_read=len(parsed.trades),
        inserted=inserted,
        duplicates=incoming - inserted - excluded,
        already_imported=False,
        errors=tuple(parsed.errors),
        breakdown=(ImportCount("trades", incoming, inserted),),
        notes=(*_source_notes(match, statement_first=True), *_broker_notes(brokers)),
        excluded=excluded,
    )


def _fill_brokers(
    repos: Repositories,
    user_id: uuid.UUID,
    file_name: str,
    trades: Sequence[Trade],
    keys: Sequence[str],
) -> int:
    """A corretora do arquivo nas linhas dele que já estavam salvas sem nenhuma: enviar de
    novo um arquivo antigo preenche o histórico. A que a pessoa escolheu nunca muda."""
    by_key = {key: trade.institution for key, trade in zip(keys, trades, strict=True)}
    filled = repos.ledger.fill_institutions(user_id, by_key=by_key)
    if filled:
        repos.audit.record(
            user_id, "import.brokers_added", f"{file_name}: {plural.count(filled, 'lançamento')}"
        )
    return filled


def _fill_matched(
    repo: LedgerRepository,
    user_id: uuid.UUID,
    trades: Sequence[Trade],
    saved: Sequence[tuple[uuid.UUID, Trade, str | None]],
    match: SourceMatch,
) -> int:
    """O mesmo para o negócio que já tinha vindo por outra fonte (extrato e Negociação)."""
    by_id = {saved[at][0]: trades[index].institution for index, at in match.duplicates.items()}
    return repo.fill_institutions(user_id, by_id=by_id)


def _broker_notes(filled: int) -> tuple[str, ...]:
    if not filled:
        return ()
    return (
        f"A corretora do arquivo entrou em {plural.count(filled, 'lançamento')} que já "
        f"{plural.pick(filled, 'estava salvo sem ela', 'estavam salvos sem ela')}.",
    )


def _wanted(key: str, only: Collection[str] | None) -> bool:
    return only is None or key in only


def _match_unsaved(
    find: Callable[[Sequence[Trade]], SourceMatch],
    trades: Sequence[Trade],
    known: Sequence[bool],
    *,
    restoring: bool,
) -> SourceMatch:
    """Comparação entre fontes. Ao trazer linhas de volta, as do arquivo já gravadas ficam
    fora: uma gêmea gravada tomaria o par da linha pedida, que entraria duplicada."""
    if not restoring:
        return find(trades)
    rows = [index for index, seen in enumerate(known) if not seen]
    match = find([trades[index] for index in rows])
    return SourceMatch(
        duplicates={rows[index]: pair for index, pair in match.duplicates.items()},
        near_misses=match.near_misses,
    )


def _action(existing: ImportRow | None) -> str:
    return "import.created" if existing is None else "import.restored"


def _check_statement_ranges(parsed: ParseResult) -> None:
    check_trade_ranges(parsed.trades)
    check_income_ranges(parsed.income)
    check_event_ranges(parsed.events)
    check_entry_ranges(m.entry for m in parsed.fixed_income)
    check_rights_ranges(parsed.rights)


def _same_file_again(  # noqa: PLR0917 - etapa interna de _import_statement
    repos: Repositories,
    user_id: uuid.UUID,
    existing: ImportRow,
    source: str,
    parsed: ParseResult,
    file_keys: "_FileKeys",
    brokers: int,
) -> ImportResult:
    """O mesmo extrato outra vez, sem nada pedido de volta: só completa os direitos de
    subscrição que uma versão antiga do app não lia."""
    total = _total_read(parsed)
    backfilled = _store_rights(repos, user_id, existing.id, parsed.rights)
    loans = _loan_notes(_store_loans(repos, user_id, existing.id, parsed.loans))
    if backfilled:
        repos.audit.record(
            user_id,
            "import.rights_added",
            f"{existing.file_name}: {plural.count(backfilled, 'movimento')} "
            "de direitos de subscrição",
        )
        found = _rights_backfilled(existing, source, total, parsed, backfilled)
        return replace(found, notes=(*found.notes, *_broker_notes(brokers), *loans))
    return _already_imported(
        existing.id,
        existing.file_name,
        source,
        "statement",
        total,
        parsed,
        file_keys.excluded(repos, user_id),
        notes=(*_broker_notes(brokers), *loans),
    )


def _import_statement(  # noqa: PLR0917 - etapa interna de import_file
    repos: Repositories,
    user_id: uuid.UUID,
    file_name: str,
    content: bytes,
    source: str,
    parsed: ParseResult,
    *,
    restore_excluded: bool,
    since: date | None,
) -> ImportResult:
    total = _total_read(parsed)
    if total == 0:
        first = parsed.errors[0].message if parsed.errors else "Arquivo vazio."
        raise EmptyImportError(f"Nada reconhecido no extrato. {first}")
    _check_statement_ranges(parsed)
    repo = repos.ledger
    safe_name = ledger_file_name(file_name)

    repo.lock_user(user_id)
    trade_keys = dedupe_keys(parsed.trades)
    income_keys = income_dedupe_keys(parsed.income)
    event_keys = event_dedupe_keys(parsed.events)
    movements = parsed.fixed_income
    line_keys = keys_in_order(
        statement_line_fields(_holding_ref(m.product), m.entry) for m in movements
    )
    file_keys = _FileKeys(trade_keys, income_keys, event_keys, line_keys)
    brokers = _fill_brokers(repos, user_id, safe_name, parsed.trades, trade_keys)
    file_hash = _file_hash(content, since)
    existing = repo.find_import_by_hash(user_id, file_hash)
    freed = file_keys.restore(repos, user_id) if restore_excluded else _FileKeys([], [], [], [])
    if existing is not None:
        if not freed.any():
            return _same_file_again(repos, user_id, existing, source, parsed, file_keys, brokers)
        # Arquivo já importado: só as linhas pedidas de volta são candidatas. Os direitos que
        # a pessoa apagou depois não voltam de carona.
        parsed = replace(parsed, rights=[])
    only = None if existing is None else freed
    chosen = (
        set(line_keys) - repo.excluded_keys(user_id, FIXED_INCOME_LINE, line_keys)
        if only is None
        else set(only.fixed)
    )
    fixed_in = len(movements if only is None else only.fixed)
    # O que segue de fora não cria investimento, não ocupa os tetos nem gera aviso.
    parsed = replace(
        parsed,
        fixed_income=[m for m, key in zip(movements, line_keys, strict=True) if key in chosen],
    )
    trades_in = len(parsed.trades if only is None else only.trades)
    income_in = len(parsed.income if only is None else only.income)
    events_in = len(parsed.events if only is None else only.events)

    _require_statement_room(repos, user_id, parsed, (trades_in, events_in, income_in))
    row = existing or repo.add_import(
        user_id=user_id,
        source=source,
        file_name=safe_name,
        file_sha256=file_hash,
        trades_read=total,
        trades_inserted=0,
    )
    mapping = repos.aliases.mapping(user_id)
    income, replaced = _store_income(
        repos, user_id, row.id, parsed.income, mapping, only=None if only is None else only.income
    )
    positions = _store_positions(
        repos,
        user_id,
        row.id,
        parsed,
        mapping,
        only=None if only is None else only.trades,
        only_events=None if only is None else only.events,
    )
    refused = _exclude_again(repos, user_id, positions, freed.trades, freed.events)
    fixed = _store_fixed_income(repos, user_id, row.id, movements, line_keys, chosen=chosen)
    rights = _store_rights(repos, user_id, row.id, parsed.rights)
    loans = _store_loans(repos, user_id, row.id, parsed.loans)
    inserted = income + positions.trades + positions.events + fixed + rights
    row.trades_inserted = inserted if existing is None else repo.count_of_import(user_id, row.id)
    excluded = file_keys.excluded(repos, user_id)
    read = total if existing is None else trades_in + income_in + events_in + fixed_in
    repos.audit.record(
        user_id,
        _action(existing),
        f"{row.file_name}: {plural.count(positions.trades, 'lançamento')}, "
        f"{plural.count(positions.events, 'evento')}, {plural.count(income, 'provento')}, "
        f"{plural.count(fixed, 'movimento')} de renda fixa, "
        f"{plural.count(rights, 'movimento')} de direitos de subscrição"
        + (
            f", {plural.count(replaced, 'estimado')} "
            f"{plural.pick(replaced, 'substituído', 'substituídos')}"
            if replaced
            else ""
        ),
    )
    return ImportResult(
        import_id=row.id,
        source=source,
        kind="statement",
        file_name=row.file_name,
        trades_read=total,
        inserted=inserted,
        # A recusada que voltou para a lista de excluídas já conta nas recusas.
        duplicates=read - inserted - len(positions.rejected) - (excluded - refused),
        already_imported=False,
        errors=tuple(parsed.errors),
        rejected=positions.rejected,
        breakdown=(
            ImportCount("trades", trades_in, positions.trades),
            ImportCount("events", events_in, positions.events),
            ImportCount("income", income_in, income),
            ImportCount("fixed_income", fixed_in, fixed),
            # Só aparece quando o extrato tem direitos ou recibos (ADR 0030).
            *((ImportCount("rights", len(parsed.rights), rights),) if parsed.rights else ()),
        ),
        skipped=tuple(sorted(parsed.skipped.items(), key=lambda item: (-item[1], item[0]))),
        notes=(
            *_statement_notes(parsed, positions),
            *_broker_notes(brokers + positions.brokers),
            *_loan_notes(loans),
        ),
        excluded=excluded,
    )


def _store_income(
    repos: Repositories,
    user_id: uuid.UUID,
    import_id: uuid.UUID,
    raw: list[IncomeEvent],
    mapping: Mapping[str, str],
    *,
    only: Collection[str] | None,
) -> tuple[int, int]:
    """Grava os proventos do arquivo: (novos, estimados substituídos). Chave e gravação
    pelo código do arquivo, depois o recálculo para o código de hoje (ADR 0013)."""
    keys = income_dedupe_keys(raw)
    known = known_flags(
        raw,
        income_fields,
        mapping,
        lambda wanted: repos.income.existing_keys(user_id, wanted),
    )
    # O valor real chegou: os estimados do mesmo ativo, tipo e pagamento saem (ADR 0011).
    # Só os que serão gravados: o provento que segue excluído não derruba estimativa.
    # A chave sai do que o arquivo diz; o tipo do reembolso, do provento do mesmo dia.
    kinds = [e.kind for e in identify_reimbursements(repos.income, user_id, renamed(raw, mapping))]
    raw = [replace(event, kind=kind) for event, kind in zip(raw, kinds, strict=True)]
    chosen = [event for event, key in zip(raw, keys, strict=True) if _wanted(key, only)]
    replaced = drop_estimates(repos.income, user_id, renamed(chosen, mapping))
    new = [
        (event, key)
        for event, key, seen in zip(raw, keys, known, strict=True)
        if not seen and _wanted(key, only)
    ]
    added = repos.income.add_events(user_id, import_id, new)
    repos.ledger.reapply_aliases(user_id, {event.ticker for event, _ in new})
    return len(added), replaced


@dataclass(frozen=True, slots=True)
class _PositionsOutcome:
    trades: int
    events: int
    rejected: tuple[ParseError, ...]
    rejected_trade_keys: tuple[str, ...]
    rejected_event_keys: tuple[str, ...]
    source_match: SourceMatch
    event_match: EventMatch
    pending_costs: int
    brokers: int = 0  # negócios de outra fonte que ganharam a corretora do extrato


def _line(lines: list[int], index: int) -> int:
    return lines[index] if index < len(lines) else 0


def _require_statement_room(
    repos: Repositories,
    user_id: uuid.UUID,
    parsed: ParseResult,
    adding: tuple[int, int, int],
) -> None:
    """Todos os tetos antes do trabalho pesado (a recusa desfaz tudo de qualquer jeito).
    `adding`: negociações, eventos e proventos que esta importação grava."""
    trades_in, events_in, income_in = adding
    require_room(repos.ledger.count_trades(user_id), trades_in, MAX_TRADES_PER_USER)
    require_room(repos.events.count(user_id), events_in, MAX_EVENTS_PER_USER)
    require_room(repos.income.count(user_id), income_in, MAX_INCOME_PER_USER)
    require_room(
        repos.holdings.count_entries(user_id),
        len(parsed.fixed_income),
        MAX_HOLDING_ENTRIES_PER_USER,
    )
    refs = {_holding_ref(m.product) for m in parsed.fixed_income}
    new_holdings = len(refs) - len(repos.holdings.by_source_refs(user_id, refs))
    require_room(repos.holdings.count(user_id), new_holdings, MAX_HOLDINGS_PER_USER)


@dataclass(frozen=True, slots=True)
class _FileKeys:
    """Chaves (`dedupe_key`) das linhas do extrato, por tipo."""

    trades: list[str]
    income: list[str]
    events: list[str]
    fixed: list[str]  # linhas de renda fixa (`statement_line_fields`)

    def any(self) -> bool:
        return bool(self.trades or self.income or self.events or self.fixed)

    def restore(self, repos: Repositories, user_id: uuid.UUID) -> "_FileKeys":
        """Tira da lista de excluídas as linhas deste arquivo e devolve as que saíram dela."""
        return _FileKeys(
            sorted(repos.ledger.include_again(user_id, "trade", self.trades)),
            sorted(repos.income.include_again(user_id, "income", self.income)),
            sorted(repos.events.include_again(user_id, "event", self.events)),
            sorted(repos.ledger.include_again(user_id, FIXED_INCOME_LINE, self.fixed)),
        )

    def excluded(self, repos: Repositories, user_id: uuid.UUID) -> int:
        """Quantas linhas do arquivo a pessoa excluiu e seguem de fora."""
        return (
            repos.ledger.count_excluded(user_id, "trade", self.trades)
            + repos.income.count_excluded(user_id, "income", self.income)
            + repos.events.count_excluded(user_id, "event", self.events)
            + repos.ledger.count_excluded(user_id, FIXED_INCOME_LINE, self.fixed)
        )


def _exclude_again(
    repos: Repositories,
    user_id: uuid.UUID,
    positions: "_PositionsOutcome",
    freed_trades: Collection[str],
    freed_events: Collection[str],
) -> int:
    """A linha trazida de volta que o ledger recusou volta para a lista de excluídas
    (e já conta nas recusas); devolve quantas foram."""
    trades = sorted(set(freed_trades).intersection(positions.rejected_trade_keys))
    events = sorted(set(freed_events).intersection(positions.rejected_event_keys))
    repos.ledger.exclude_lines(user_id, "trade", trades)
    repos.events.exclude_lines(user_id, "event", events)
    return len(trades) + len(events)


def _store_positions(
    repos: Repositories,
    user_id: uuid.UUID,
    import_id: uuid.UUID,
    parsed: ParseResult,
    mapping: Mapping[str, str],
    *,
    only: Collection[str] | None,
    only_events: Collection[str] | None,
) -> _PositionsOutcome:
    """Liquidações e eventos novos que cabem no ledger salvo; o resto vira recusa. Chave e
    gravação pelo código do arquivo; comparação e validação pelo código de hoje (ADR 0013)."""
    repo = repos.ledger
    trade_keys = dedupe_keys(parsed.trades)
    event_keys = event_dedupe_keys(parsed.events)
    known_trades = known_flags(
        parsed.trades, trade_fields, mapping, lambda wanted: repo.existing_keys(user_id, wanted)
    )
    saved_events = known_keys(
        parsed.events,
        event_fields,
        mapping,
        lambda wanted: repos.events.existing_keys(user_id, wanted),
    )
    parsed_trades = renamed(parsed.trades, mapping)
    parsed_events = renamed(parsed.events, mapping)
    stored = repo.list_trades_with_source(user_id)
    saved = [(trade, source) for _, trade, source in stored]
    match = _match_unsaved(
        lambda rows: settled_duplicates(rows, saved),
        parsed_trades,
        known_trades,
        restoring=only is not None,
    )
    _adopt(repo, user_id, stored, match)
    brokers = _fill_matched(repo, user_id, parsed_trades, stored, match)

    # Ao trazer linhas de volta, só elas procuram par: o evento que a pessoa lançou à mão
    # depois de excluir a linha é o mesmo, e entraria duas vezes.
    unmatched = [
        key if key is not None or _wanted(wanted, only_events) else wanted
        for key, wanted in zip(saved_events, event_keys, strict=True)
    ]
    event_match = _match_events(
        repos, user_id, import_id, parsed, parsed_events, unmatched, event_keys
    )

    # (entrada de hoje, entrada do arquivo, chave, linha), negociações antes dos eventos.
    candidates: list[tuple[LedgerEntry, LedgerEntry, str, int]] = [
        (trade, parsed.trades[i], key, _line(parsed.trade_lines, i))
        for i, (trade, key) in enumerate(zip(parsed_trades, trade_keys, strict=True))
        if not known_trades[i] and i not in match.duplicates and _wanted(key, only)
    ]
    candidates += [
        (event, parsed.events[i], key, _line(parsed.event_lines, i))
        for i, (event, key) in enumerate(zip(parsed_events, event_keys, strict=True))
        if saved_events[i] is None and i not in event_match.duplicates and _wanted(key, only_events)
    ]
    # Só o ledger dos ativos candidatos: os outros não interferem (ver `apply_candidates`).
    saved_ledger = ledger_of_tickers(repo, user_id, {entry.ticker for entry, *_ in candidates})
    outcome = apply_candidates(saved_ledger, [entry for entry, *_ in candidates])
    accepted = [candidates[i] for i in outcome.accepted]
    new_trades = [(raw, key) for _, raw, key, _ in accepted if isinstance(raw, Trade)]
    new_events = [(raw, key) for _, raw, key, _ in accepted if isinstance(raw, CorporateEvent)]
    trades = repo.add_trades(user_id, import_id, new_trades, settlement_dates=True)
    events = repos.events.add_events(user_id, import_id, new_events)
    repo.reapply_aliases(user_id, {raw.ticker for _, raw, _, _ in accepted})
    # O que entrou fecha, ativo a ativo; erro desfaz tudo.
    revalidate(repo, user_id, {raw.ticker for _, raw, _, _ in accepted})
    rejected = tuple(
        ParseError(candidates[i][3], f"Não entrou ({candidates[i][1].ticker}): {reason}")
        for i, reason in outcome.rejected
    )
    return _PositionsOutcome(
        trades=trades,
        events=len(events),
        rejected=rejected,
        rejected_trade_keys=tuple(
            candidates[i][2] for i, _ in outcome.rejected if isinstance(candidates[i][1], Trade)
        ),
        rejected_event_keys=tuple(
            candidates[i][2]
            for i, _ in outcome.rejected
            if isinstance(candidates[i][1], CorporateEvent)
        ),
        source_match=match,
        event_match=event_match,
        brokers=brokers,
        pending_costs=sum(1 for event, _ in new_events if event.cost_pending),
    )


def _match_events(  # noqa: PLR0917 - o arquivo, as chaves dele e de quem é a carteira
    repos: Repositories,
    user_id: uuid.UUID,
    import_id: uuid.UUID,
    parsed: ParseResult,
    events: Sequence[CorporateEvent],
    saved: Sequence[str | None],
    keys: Sequence[str],
) -> EventMatch:
    """Os eventos que a pessoa lançou à mão e o extrato confirma passam a ser do arquivo (ADR
    0031): ficam com a chave da linha e com a fração que ela traz, para o leilão fechar; data,
    tipo e custo seguem os da pessoa, e a quantidade nunca diminui. Havendo uma linha por
    corretora, a primeira fica no evento dela e as outras entram ao lado. `events` já vem com
    o código de hoje; `saved` é a chave guardada que reconhece cada linha."""
    tickers = {event.ticker for event in events}
    same = {key for key in saved if key is not None}
    free: list[CorporateEventRow] = []
    for row in repos.events.list_rows(user_id) if events else []:
        if row.import_id is None and row.ticker in tickers:
            if row.dedupe_key in same:  # a linha é igual à dela, sem nada a completar
                repos.events.confirm(row, import_id)
            else:
                free.append(row)
    manual = [to_corporate_event(row) for row in free]
    new = [i for i, key in enumerate(saved) if key is None]
    found = stated_events([events[i] for i in new], manual)
    lines: defaultdict[int, list[int]] = defaultdict(list)
    for position, mine in found.duplicates.items():
        lines[mine].append(new[position])
    touched: set[str] = set()
    others: list[tuple[CorporateEvent, str]] = []
    for index, (first, *rest) in lines.items():
        row, entered = free[index], manual[index]
        stated = sum((events[i].quantity for i in (first, *rest)), Decimal(0))
        quantity = events[first].quantity + max(Decimal(0), entered.quantity - stated)
        original = row.ticker_before or row.ticker
        repos.events.confirm(row, import_id)
        repos.events.edit(
            row, replace(entered, quantity=quantity), ticker=original, key=keys[first]
        )
        beside = [
            replace(entered, ticker=raw.ticker, quantity=raw.quantity)
            for raw in (parsed.events[i] for i in rest)
        ]
        others += zip(beside, (keys[i] for i in rest), strict=True)
        touched |= {original, *(event.ticker for event in beside)}
    if touched:
        repos.events.add_events(user_id, import_id, others)
        repos.ledger.reapply_aliases(user_id, touched)
        revalidate(repos.ledger, user_id, touched)
    return EventMatch(
        {new[position]: mine for position, mine in found.duplicates.items()}, found.near_misses
    )


def _give_back_events(repos: Repositories, user_id: uuid.UUID, import_id: uuid.UUID) -> None:
    """Desfazer a importação não apaga o evento que a pessoa tinha lançado: ele volta a ser
    dela, com a quantidade de antes e uma chave própria (o arquivo pode confirmá-lo de novo)."""
    for row in repos.events.confirmed_by(user_id, import_id):
        original, own = row.ticker_before or row.ticker, row.dedupe_key
        event = to_corporate_event(row)
        if row.typed_quantity is not None:
            event = replace(event, ticker=original, quantity=row.typed_quantity)
        taken = partial(_keys_of_others, repos.events, user_id, own)
        key = first_free_key(event_fields(event), taken)
        repos.events.give_back(row, event, ticker=original, key=key)
        repos.ledger.reapply_aliases(user_id, {original})


def _keys_of_others(
    events: CorporateEventRepository, user_id: uuid.UUID, own: str, keys: list[str]
) -> set[str]:
    return events.existing_keys(user_id, keys) - {own}


def _retime(
    repo: LedgerRepository,
    user_id: uuid.UUID,
    trades: Sequence[Trade],
    saved: Sequence[tuple[uuid.UUID, Trade, str | None]],
    match: SourceMatch,
) -> None:
    """Negócio que já veio pelo extrato (data de liquidação): passa a valer a data do
    pregão e os custos da fonte nova. Vale também quando a B3 juntou vários negócios
    do mesmo pregão numa liquidação só (custos somados). Mesmo sem mudar data nem custo,
    o par confirma o pregão e tira a marca de liquidação (o mês do IR deixa de ser
    estimativa).
    """
    groups: dict[int, list[Trade]] = {}
    for index, saved_index in match.duplicates.items():
        groups.setdefault(saved_index, []).append(trades[index])
    for saved_index, group in groups.items():
        trade_id, _, _ = saved[saved_index]
        fees = sum((t.fees.amount for t in group), Decimal(0))
        repo.retime_trade(user_id, trade_id, group[0].trade_date, fees)
    _adopt(repo, user_id, saved, match)


def _adopt(
    repo: LedgerRepository,
    user_id: uuid.UUID,
    saved: Sequence[tuple[uuid.UUID, Trade, str | None]],
    match: SourceMatch,
) -> None:
    """O lançamento que uma nota criou e o arquivo confirmou passa a ser do arquivo."""
    ids = {saved[i][0] for i in match.duplicates.values() if saved[i][2] == NOTE_SOURCE}
    repo.adopt_note_trades(user_id, ids)


def _source_notes(match: SourceMatch, *, statement_first: bool) -> tuple[str, ...]:
    notes: list[str] = []
    twins = len(match.duplicates)
    if twins and statement_first:
        notes.append(
            f"{plural.count(twins, 'negócio')} {plural.pick(twins, 'já veio', 'já vieram')} "
            "pelo extrato de Movimentação: "
            + plural.pick(twins, "não foi duplicado e passou", "não foram duplicados e passaram")
            + " a usar a data do pregão."
        )
    elif twins:
        notes.append(
            f"{plural.count(twins, 'liquidação', 'liquidações')} "
            f"{plural.pick(twins, 'já estava lançada', 'já estavam lançadas')} por outra fonte e "
            f"{plural.pick(twins, 'não foi duplicada', 'não foram duplicadas')}."
        )
    near = match.near_misses
    if near:
        notes.append(
            f"{plural.count(near, 'lançamento')} {plural.pick(near, 'parece', 'parecem')} já "
            "existir por outra fonte (mesmo ativo e lado na mesma semana, com quantidade ou "
            "preço diferentes). Confira em Lançamentos para não contar duas vezes."
        )
    return tuple(notes)


def _event_notes(match: EventMatch) -> tuple[str, ...]:
    notes: list[str] = []
    twins = len(match.duplicates)
    if twins:
        notes.append(
            f"{plural.count(twins, 'evento')} do extrato "
            f"{plural.pick(twins, 'já estava lançado', 'já estavam lançados')} "
            f"à mão e {plural.pick(twins, 'não foi duplicado', 'não foram duplicados')}."
        )
    near = match.near_misses
    if near:
        notes.append(
            f"{plural.count(near, 'evento')} do extrato {plural.pick(near, 'parece', 'parecem')} "
            "já existir com outra quantidade (mesmo ativo, na mesma época). Confira em "
            "Lançamentos, Eventos, para não contar duas vezes."
        )
    return tuple(notes)


def _holding_ref(product: str) -> str:
    return hashlib.sha256(product.casefold().encode()).hexdigest()


def _store_fixed_income(
    repos: Repositories,
    user_id: uuid.UUID,
    import_id: uuid.UUID,
    movements: list[FixedIncomeMovement],
    line_keys: list[str],
    *,
    chosen: Collection[str],
) -> int:
    """Um investimento por produto (criado na primeira vez) e os aportes e resgates.

    Recebe o arquivo inteiro, com a chave de cada linha, e grava só as de `chosen`: a chave de
    linhas iguais depende da ordem no arquivo, então não dá para cortar antes."""
    refs = {
        _holding_ref(m.product): m
        for m, line in zip(movements, line_keys, strict=True)
        if line in chosen
    }
    if not refs:
        return 0
    holdings = repos.holdings.by_source_refs(user_id, refs)
    missing = [ref for ref in refs if ref not in holdings]
    require_room(repos.holdings.count(user_id), len(missing), MAX_HOLDINGS_PER_USER)
    for ref in missing:
        first = refs[ref]
        holdings[ref] = repos.holdings.add(
            user_id,
            name=first.product[:80],
            asset_class=first.asset_class.value,
            currency=Currency.BRL.value,
            institution=None,
            is_emergency_reserve=False,
            source_ref=ref,
        )
    kept = [
        (holdings[ref].id, m.entry, line)
        for m, line in zip(movements, line_keys, strict=True)
        if (ref := _holding_ref(m.product)) in refs
    ]
    keys = keys_in_order(holding_entry_fields(owner, entry) for owner, entry, _ in kept)
    known = repos.holdings.existing_entry_keys(user_id, keys)
    new = [
        (owner, entry, key)
        for (owner, entry, line), key in zip(kept, keys, strict=True)
        if line in chosen and key not in known
    ]
    return len(repos.holdings.add_entries(user_id, import_id, new))


def _store_rights(
    repos: Repositories, user_id: uuid.UUID, import_id: uuid.UUID, moves: list[RightsMove]
) -> int:
    """Movimentos de direitos (ADR 0030), sem repetir: valem também para um extrato já
    importado antes de a carteira guardá-los (o mesmo arquivo de novo os traz)."""
    if not moves:
        return 0
    keys = rights_keys(moves)
    known = repos.rights.existing_keys(user_id, keys)
    new = [(move, key) for move, key in zip(moves, keys, strict=True) if key not in known]
    if not new:
        return 0
    require_room(repos.rights.count(user_id), len(new), MAX_RIGHTS_MOVES_PER_USER)
    return repos.rights.add(user_id, import_id, new)


def _store_loans(
    repos: Repositories, user_id: uuid.UUID, import_id: uuid.UUID, exits: list[LoanExit]
) -> int:
    """Saídas de empréstimo sem volta no arquivo, sem repetir. Como os direitos, valem também
    para um extrato já importado: enviar o mesmo arquivo de novo as completa."""
    if not exits:
        return 0
    keys = keys_in_order(loan_fields(out) for out in exits)
    require_room(repos.ledger.count_loan_exits(user_id), len(exits), MAX_LOAN_EXITS_PER_USER)
    return repos.ledger.add_loan_exits(user_id, import_id, list(zip(exits, keys, strict=True)))


def _loan_notes(stored: int) -> tuple[str, ...]:
    if not stored:
        return ()
    return (
        f"{plural.count(stored, 'saída')} de ações sem preço (empréstimo) sem a volta neste "
        "arquivo: continuam suas. Se uma compra igual aparecer depois, o app pergunta se é a "
        "volta.",
    )


def _rights_backfilled(
    existing: ImportRow, source: str, total: int, parsed: ParseResult, inserted: int
) -> ImportResult:
    """Extrato já importado que trouxe só os direitos e recibos que faltavam."""
    existing.trades_inserted += inserted
    return ImportResult(
        import_id=existing.id,
        source=source,
        kind="statement",
        file_name=existing.file_name,
        trades_read=total,
        inserted=inserted,
        duplicates=total - inserted,
        already_imported=False,
        errors=tuple(parsed.errors),
        breakdown=(ImportCount("rights", len(parsed.rights), inserted),),
        notes=(_RIGHTS_NOTE,),
    )


_RIGHTS_NOTE = (
    "Direitos e recibos de subscrição aparecem em Posições, à parte: não entram no preço "
    "médio nem na alocação; a venda de direitos entra no imposto do mês (15%)."
)


def _statement_notes(parsed: ParseResult, positions: _PositionsOutcome) -> tuple[str, ...]:
    notes: list[str] = []
    if positions.pending_costs:
        notes.append(
            f"{positions.pending_costs} "
            + plural.pick(
                positions.pending_costs,
                "bonificação ou subscrição",
                "bonificações ou subscrições",
            )
            + " sem custo por ação: informe em Lançamentos, Eventos, para o preço médio "
            "ficar certo."
        )
    notes.extend(_source_notes(positions.source_match, statement_first=False))
    notes.extend(_event_notes(positions.event_match))
    if positions.trades:
        notes.append(
            "O extrato não traz corretagem nem emolumentos e usa a data de liquidação: "
            "o preço médio fica sem esses custos."
        )
    if parsed.rights:
        notes.append(_RIGHTS_NOTE)
    closes = sum(1 for m in parsed.fixed_income if m.entry.kind is HoldingEntryKind.CLOSE)
    if closes:
        notes.append(
            f"{plural.count(closes, 'vencimento')} sem valor no extrato: "
            + plural.pick(
                closes, "o investimento foi encerrado", "os investimentos foram encerrados"
            )
            + " pelo valor aplicado. Informe o saldo final na data do vencimento para ver o "
            "rendimento."
        )
    if parsed.fixed_income:
        notes.append(
            "Renda fixa e Tesouro entram pelos aportes e resgates; informe o saldo atual "
            "em Renda fixa e outros para ver o rendimento."
        )
    return tuple(notes)


def _already_imported(  # noqa: PLR0917 - campos do resultado
    import_id: uuid.UUID,
    file_name: str,
    source: str,
    kind: str,
    read: int,
    parsed: ParseResult,
    excluded: int,
    *,
    notes: tuple[str, ...] = (),
) -> ImportResult:
    return ImportResult(
        import_id=import_id,
        source=source,
        kind=kind,
        file_name=file_name,
        trades_read=read,
        inserted=0,
        duplicates=read - excluded,
        already_imported=True,
        errors=tuple(parsed.errors),
        notes=notes,
        excluded=excluded,
    )


def delete_import(repos: Repositories, user_id: uuid.UUID, import_id: uuid.UUID) -> None:
    repo = repos.ledger
    repo.lock_user(user_id)
    row = repo.get_import(user_id, import_id)
    if row is None:
        raise ImportNotFoundError("Importação não encontrada.")
    file_name = row.file_name
    touched = repos.holdings.holdings_of_import(user_id, import_id)
    tickers = repo.tickers_of_import(user_id, import_id)  # antes de apagar
    _give_back_events(repos, user_id, import_id)
    # Proventos, eventos e movimentos importados saem junto (ON DELETE CASCADE).
    repo.delete_import(user_id, import_id)
    repos.holdings.delete_empty_imported(user_id, touched)
    try:
        revalidate(repo, user_id, tickers)
    except DomainError:
        raise ImportInUseError(
            "Não é possível desfazer: lançamentos de outras importações dependem desta."
        ) from None
    forget_orphans(repo, repos.audit, user_id)
    repos.audit.record(user_id, "import.deleted", file_name)


def load_portfolio(repo: LedgerRepository, user_id: uuid.UUID) -> PortfolioPreview:
    entries = repo.list_ledger(user_id)
    return PortfolioPreview(
        source="ledger",
        trades_read=len(entries),
        errors=(),
        state=build_portfolio(entries),
        costs=tuple(trading_costs(entries)),
        brokers=brokers_by_ticker(entries),
        broker_split=broker_split(entries),
        entries=entries,
    )
