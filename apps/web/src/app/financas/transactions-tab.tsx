"use client";

import { useCallback, useEffect, useRef, useState } from "react";

import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { usePortfolio } from "@/components/portfolio-provider";
import { RevealGate } from "@/components/reveal-gate";
import { Segmented } from "@/components/segmented";
import { ShowMore } from "@/components/show-more";
import { useResource } from "@/components/use-resource";
import { useWide } from "@/components/use-wide";
import * as api from "@/lib/api";
import {
  type Context,
  fieldsOf,
  linksById,
  markedSums,
  peopleIn,
  rangeOf,
  readTable,
  sortEntries,
  TABLE_KEY,
  tableCsv,
  type TableChoice,
} from "@/lib/entry-columns";
import { entryOf } from "@/lib/entry-name";
import { type FinanceCategory, institutionLabel } from "@/lib/finance";
import { formatDate, formatDay, formatMoney } from "@/lib/format";
import { linkPlan, type LinkPlan, owedBy } from "@/lib/link-marked";
import { firstPage, limitFor, remaining, showMore } from "@/lib/paging";
import { readOwn, writeOwn } from "@/lib/person-store";
import { waysById } from "@/lib/payment-ways";
import { count } from "@/lib/plural";
import { leftOf } from "@/lib/reconcile";
import {
  byCategory,
  type Hint,
  hintsOf,
  looseIncome,
  monthMoney,
  nextPending,
  NO_CATEGORY,
} from "@/lib/reconcile";
import { saveFile } from "@/lib/save-file";
import {
  byDay,
  type Filters,
  hasFilter,
  matches,
  NO_FILTERS,
  SOURCES,
  totals,
  transactionsCsv,
} from "@/lib/transaction-filters";
import { NO_PEOPLE, peopleOf, searchText } from "@/lib/transaction-details";
import { whenFree } from "@/lib/when-free";

import { BoxUsesCard } from "./box-uses-card";
import { BulkEdit } from "./bulk-edit";
import { SettlePanel, type SettleSource } from "./settle-panel";
import { ClearLinks } from "./clear-links";
import { CategoryOptions } from "./category-options";
import { ColumnPicker } from "./column-picker";
import { EntriesSwitch, type EntriesView } from "./entries-switch";
import { EntryEditor } from "./entry-editor";
import { EntryInsights } from "./entry-insights";
import { EntryTable } from "./entry-table";
import type { TabName } from "./finance-view";
import { acceptHint, acceptHints, HintNote } from "./hint-note";
import { LinkMarked } from "./link-marked";
import { MoreFilters } from "./more-filters";
import { RecurringEntries } from "./recurring-entries";
import { SavedFilters } from "./saved-filters";
import { ForeignTaxCard } from "./foreign-tax-card";
import { RepeatedCard } from "./repeated-card";
import { LinkedReimbursements, MonthIncome, Receivables } from "./review-cards";
import { ReviewHead } from "./review-head";
import type { Run } from "./run";
import { SavingsCard } from "./savings-card";
import { TagLimits } from "./tag-limits";
import { TagTotals } from "./tag-totals";
import { TransactionRow } from "./transaction-row";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CHIP,
  FIELD,
  FIELD_BASE,
  ROW_LINK,
} from "@/components/ui";

/** O teto da API para mudar de uma vez. */
const MAX_BULK = 500;

const PICK = `${FIELD_BASE} min-w-0 max-sm:flex-1 max-sm:basis-36 sm:max-w-52`;

/** Só entradas mostra as categorias de receita; só saídas, as de gasto. */
const KIND_OF: Partial<Record<string, FinanceCategory["kind"]>> = { in: "income", out: "expense" };

const loadPeople = async () => peopleOf(await whenFree(api.getReceivables));

/** A janela aberta: um novo, um da lista, ou a fila dos que faltam. */
type Open =
  | { kind: "new" }
  // `links`: já nas devoluções dele.
  | { kind: "one"; id: string; links?: boolean }
  // `id` nulo: o próximo que falta, já com a lista relida.
  | { kind: "queue"; id: string | null; done: ReadonlySet<string> };

const NONE: ReadonlySet<string> = new Set();

type Notice = {
  ok: boolean;
  text: string;
  /** Como estavam os que acabaram de mudar. */
  undo?: api.EntryFields[];
  /** A categoria escolhida na tabela, para oferecer os parecidos. */
  similar?: { id: string; category: string };
};

/**
 * Todos os lançamentos, de qualquer conta ou cartão, numa lista só. "Para resolver" mostra os do
 * mês que ainda não dizem o que são, com a pergunta do app em cada um e a fila um por um.
 */
export function TransactionsTab({
  review,
  start,
  onView,
  month,
  accounts,
  categories,
  hidden,
  onChanged,
  onRecurringChanged,
  onMonth,
  onOpen,
}: {
  /** "Para resolver" em vez de "Todos". */
  review: boolean;
  /** Os filtros de quem veio de um gráfico. */
  start?: Partial<Filters>;
  /** As outras visões de Lançamentos; lembretes e por renda são outras telas. */
  onView: (view: EntriesView) => void;
  month: string;
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  onChanged: () => Promise<void>;
  /** Um recorrente foi criado, editado ou apagado (as sugestões do histórico ficam velhas). */
  onRecurringChanged: () => void;
  onMonth: (month: string) => void;
  onOpen: (tab: TabName) => void;
}) {
  const { session } = usePortfolio();
  const email = session.kind === "signed-in" ? session.account.email : "";
  const [view, setView] = useState<TableChoice>(() => readTable(readOwn(TABLE_KEY, email)));
  const keepView = (patch: Partial<TableChoice>) => {
    const next = { ...view, ...patch };
    setView(next);
    writeOwn(TABLE_KEY, email, JSON.stringify(next));
  };
  // No celular, as colunas não cabem: continua em lista.
  const wide = useWide();
  const table = wide && view.table;
  const [chosen, setFilters] = useState<Filters>({ ...NO_FILTERS, ...start });
  // "Para resolver" é sempre do mês e quase sempre sem categoria: esses filtros não aparecem lá.
  const filters = review
    ? {
        ...chosen,
        category: "",
        subcategory: undefined,
        pending: false,
        year: false,
        day: undefined,
      }
    : chosen;
  const [order, setOrder] = useState<"day" | "category">("day");
  // Muda a cada gravação: os cartões que leem por conta própria releem.
  const [version, setVersion] = useState(0);
  // Mês e filtros valem como "escopo": ao mudar, a lista volta à primeira página.
  const scope = [
    month,
    filters.account,
    filters.category,
    filters.q,
    filters.pending,
    filters.year,
    filters.way,
    filters.day,
    filters.person,
    filters.link,
    filters.min,
    filters.max,
    filters.installments,
    filters.others,
    filters.reminder,
    filters.paid,
    filters.bank,
    filters.source,
    filters.subcategory,
    review,
    order,
  ].join("|");
  const [paging, setPaging] = useState(() => firstPage(scope));
  const limit = limitFor(paging, scope);
  const load = useCallback(
    () =>
      api.listFinanceTransactions({
        month,
        account_id: chosen.account || undefined,
        category_id: chosen.category && chosen.category !== "none" ? chosen.category : undefined,
        uncategorized: chosen.category === "none",
        whole_year: chosen.year,
      }),
    [month, chosen.account, chosen.category, chosen.year],
  );
  const list = useResource(load);
  const loadPending = useCallback(() => whenFree(() => api.getReconciliation(month)), [month]);
  const waiting = useResource(loadPending);
  const loadBox = useCallback(() => whenFree(() => api.getBoxUses(month)), [month]);
  // Um extra: se falhar, a lista segue sem ele.
  const box = useResource(loadBox);
  // Extras da linha: se falharem, ela só diz menos.
  const subs = useResource(api.listSubcategories);
  const debts = useResource(loadPeople);
  const needsLinks = table || filters.link !== undefined;
  const loadLinks = useCallback(
    async () =>
      needsLinks ? linksById(await api.listEntryLinks(month, !review && chosen.year)) : null,
    [needsLinks, month, review, chosen.year],
  );
  const links = useResource(loadLinks);
  const needsWays =
    filters.paid !== undefined || (table && view.columns.some((c) => c.id === "way" && c.on));
  const loadWays = useCallback(
    async () =>
      needsWays
        ? waysById(await whenFree(() => api.listEntryWays(month, !review && chosen.year)))
        : null,
    [needsWays, month, review, chosen.year],
  );
  const wayList = useResource(loadWays);
  const [open, setOpen] = useState<Open | null>(null);
  // Resolvidos na própria linha: ficam até a pessoa sair daqui, para "aplicar a parecidos".
  const [kept, setKept] = useState<ReadonlySet<string>>(NONE);
  const [picked, setPicked] = useState<ReadonlySet<string> | null>(null);
  const [lastPick, setLastPick] = useState<string | null>(null);
  const [bulk, setBulk] = useState(false);
  const [picking, setPicking] = useState(false);
  const [clearing, setClearing] = useState(false);
  const [linking, setLinking] = useState<LinkPlan | null>(null);
  const [settling, setSettling] = useState<SettleSource | null>(null);
  const [notice, setNotice] = useState<Notice | null>(null);
  const [busy, setBusy] = useState(false);
  const names = new Map(accounts.map((a) => [a.id, a.name]));
  const bankOf = new Map(accounts.map((a) => [a.id, a.institution]));
  const banks = [...new Set(bankOf.values())].sort((a, b) =>
    institutionLabel(a).localeCompare(institutionLabel(b), "pt-BR"),
  );
  const active = accounts.filter((a) => !a.archived);

  const refresh = async () => {
    await Promise.all([
      list.reload(),
      waiting.reload(),
      box.reload(),
      subs.reload(),
      debts.reload(),
      links.reload(),
      wayList.reload(),
      onChanged(),
    ]);
    setVersion((n) => n + 1);
  };
  const run: Run = async (action) => {
    setBusy(true);
    setNotice(null);
    try {
      await action();
      await refresh();
      return true;
    } catch (err) {
      setNotice({ ok: false, text: err instanceof Error ? err.message : "Não deu certo." });
      return false;
    } finally {
      setBusy(false);
    }
  };

  const data = waiting.state.kind === "ready" ? waiting.state.data : null;
  const pending = new Set(data?.pending);
  const hints = data ? hintsOf(data) : new Map<string, never>();
  const guesses = [...hints.values()].flatMap((h) => (h.kind === "category" ? [h.guess] : []));
  const cards = new Set(accounts.filter((a) => a.kind === "credit_card").map((a) => a.id));
  const boxed = new Set(
    box.state.kind === "ready"
      ? box.state.data.items
          .filter((item) => !item.suggested)
          .flatMap((item) => item.expenses.map((e) => e.id))
      : [],
  );
  const state = review ? waiting.state : list.state;
  const all = review
    ? (data?.transactions ?? []).filter(
        (item) =>
          (pending.has(item.id) || kept.has(item.id)) &&
          (filters.account === "" || filters.account === item.account_id),
      )
    : list.state.kind === "ready"
      ? list.state.data
      : [];
  const subcategories = subs.state.kind === "ready" ? subs.state.data : [];
  const inCategory = subcategories.filter((sub) => sub.category_id === filters.category);
  const people = debts.state.kind === "ready" ? debts.state.data : NO_PEOPLE;
  const linked = links.state.kind === "ready" ? links.state.data : null;
  const ways = wayList.state.kind === "ready" ? wayList.state.data : null;
  const context: Context = {
    accounts: names,
    categories,
    subcategories,
    people,
    links: linked ?? new Map(),
    boxed,
    ways: ways ?? undefined,
  };
  const keep = (item: api.FinanceTransaction, known = ways) =>
    matches(item, filters, {
      text: searchText(item, subcategories, people),
      people: peopleIn(item, people),
      linked: linked?.has(item.id),
      bank: bankOf.get(item.account_id),
      way: known?.get(item.id),
    });
  const matching = all.filter((item) => keep(item));
  const shown = table ? sortEntries(matching, view.sort, context) : matching;
  const columns = view.columns.filter((c) => c.on).map((c) => c.id);
  const everyone = [
    ...new Set(
      [...people.owes.values()]
        .flatMap((d) => d.map((x) => x.who))
        .concat(
          [...people.paid.values()],
          all.flatMap((item) => item.related),
        ),
    ),
  ]
    .filter((name): name is string => Boolean(name))
    .sort((a, b) => a.localeCompare(b, "pt-BR"));
  const marked = picked ? shown.filter((item) => picked.has(item.id)) : [];

  // A fila anda depois de reler: o que uma regra resolveu junto não aparece de novo.
  if (open?.kind === "queue" && open.id === null && data) {
    const next = nextPending(data.transactions, pending, open.done);
    setOpen(next ? { ...open, id: next.id, done: new Set([...open.done, next.id]) } : null);
  }
  const editing = open?.kind === "new" ? null : (open?.id ?? null);
  const current = data?.transactions.find((item) => item.id === editing) ?? null;
  const hint = editing === null ? undefined : hints.get(editing);
  const place = shown.findIndex((item) => item.id === editing);
  const after = shown[place + 1]?.id;
  const next =
    open?.kind === "queue"
      ? () => setOpen({ ...open, id: null })
      : open?.kind === "one" && place !== -1 && after !== undefined
        ? () => setOpen({ kind: "one", id: after })
        : undefined;
  const accountName = (id: string) => names.get(id) ?? "outra conta";

  /** Uma mudança na linha da tabela, com o desfazer ao lado do aviso. */
  const edit = async (item: api.FinanceTransaction, patch: Partial<api.EntryFields>) => {
    const old = fieldsOf(item);
    setKept((ids) => new Set([...ids, item.id]));
    const ok = await run(() => api.setEntryFields([{ ...old, ...patch }]));
    if (ok)
      setNotice({
        ok: true,
        text: `${entryOf(item).name}: salvo.`,
        undo: [old],
        similar: patch.category_id ? { id: item.id, category: patch.category_id } : undefined,
      });
  };
  /** O lembrete escrito na tabela: o dia, se havia, continua. */
  const remind = (item: api.FinanceTransaction, text: string) =>
    run(() =>
      text.trim()
        ? api.setReminder(item.id, text.trim(), item.reminder_on)
        : api.clearReminder(item.id),
    ).then((ok) => {
      if (ok) setNotice({ ok: true, text: `${entryOf(item).name}: lembrete salvo.` });
    });
  const undo = async (items: api.EntryFields[]) => {
    if (await run(() => api.setEntryFields(items))) setNotice({ ok: true, text: "Desfeito." });
  };
  const change = async (items: api.FinanceTransaction[], changes: api.SeveralChanges) => {
    const old = items.map(fieldsOf);
    const ok = await run(() =>
      api.updateEntries(
        items.map((item) => item.id),
        changes,
      ),
    );
    if (ok) setNotice({ ok: true, text: changedText(items.length), undo: old });
  };
  const accept = (found: { item: api.FinanceTransaction; hint: Hint }[]) =>
    run(() => acceptHints(found)).then((ok) => {
      if (ok) setPicked(null);
    });
  const link = () => {
    const plan = linkPlan(marked);
    if (typeof plan === "string") return setNotice({ ok: false, text: plan });
    void run(async () => {
      // Tudo já é de alguém em A receber: o acerto também cuida da sobra e das parcelas.
      const owed = owedBy(plan, (await whenFree(api.getReceivables)).open);
      if (owed === null || plan.transfer) return setLinking(plan);
      setSettling({
        body: { income_id: plan.anchor.id },
        title: `${entryOf(plan.anchor).name}, em ${formatDate(plan.anchor.posted_on)}`,
        amount: leftOf(plan.anchor),
        who: null,
        marked: owed,
      });
    });
  };
  const show = (next: EntriesView) => {
    setKept(NONE);
    setPicked(null);
    setNotice(null);
    onView(next);
  };
  const toggle = (id: string) =>
    setPicked((old) => {
      const now = new Set(old);
      if (!now.delete(id)) now.add(id);
      return now;
    });
  const mark = (id: string, range: boolean) => {
    setLastPick(id);
    if (!range) return toggle(id);
    const ids = shown.slice(0, limit).map((item) => item.id);
    setPicked((old) => new Set([...(old ?? []), ...rangeOf(ids, lastPick, id)]));
  };
  const row = (item: api.FinanceTransaction) => (
    <TransactionRow
      key={item.id}
      item={item}
      account={names.get(item.account_id) ?? "Conta"}
      categories={categories}
      subcategories={subcategories}
      people={people}
      hidden={hidden}
      hint={review ? hints.get(item.id) : null}
      fromBox={boxed.has(item.id)}
      accountName={accountName}
      picked={picked && picked.has(item.id)}
      onPick={() => toggle(item.id)}
      onEdit={() => setOpen({ kind: "one", id: item.id })}
      onChoose={() => setKept((old) => new Set([...old, item.id]))}
      onReload={async () => {
        await Promise.all([list.reload(), waiting.reload()]);
      }}
      onChanged={refresh}
    />
  );

  // O total é da categoria inteira, também quando a lista mostra só o começo dela.
  const kinds = new Map(categories.map((c) => [c.id, c]));
  const sorted = byCategory(!review && order === "category" ? shown : [], kinds);
  const infos = new Map(
    sorted.map(({ name, items, totals: sums }) => [
      name,
      [
        count(items.length, "lançamento", "lançamentos"),
        // Sem categoria, a soma misturaria entradas e saídas que não têm relação.
        ...(name === NO_CATEGORY ? [] : sums.map((t) => formatMoney(t.total, t.currency, hidden))),
      ].join(" · "),
    ]),
  );
  const groups =
    !review && order === "category"
      ? byCategory(sorted.flatMap((g) => g.items).slice(0, limit), kinds).map((g) => ({
          key: g.name,
          title: g.name,
          info: infos.get(g.name) ?? null,
          items: g.items,
        }))
      : byDay(shown.slice(0, limit)).map(({ day, items }) => ({
          key: day,
          title: formatDay(day),
          info: null,
          items,
        }));

  function download() {
    // Na tabela, o arquivo sai como ela está: as mesmas colunas, na mesma ordem.
    const csv = table
      ? tableCsv(shown, columns, context)
      : transactionsCsv(shown, {
          account: (id) => names.get(id) ?? "Conta",
          category: (id) => (id === null ? "" : (kinds.get(id)?.name ?? "")),
        });
    saveFile({
      blob: new Blob([csv], { type: "text/csv;charset=utf-8" }),
      fileName: `lancamentos-${filters.year ? month.slice(0, 4) : month}.csv`,
    });
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <EntriesSwitch view={review ? "review" : "all"} onView={show} pending={pending.size} />
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 max-sm:w-full">
          <button
            type="button"
            onClick={() => setClearing(true)}
            disabled={busy || accounts.length === 0}
            className={ROW_LINK}
          >
            Limpar vínculos do mês
          </button>
          <button
            type="button"
            onClick={() => setOpen({ kind: "new" })}
            disabled={active.length === 0}
            className={`${review ? BTN_SECONDARY : BTN_PRIMARY} max-sm:w-full`}
          >
            Novo lançamento
          </button>
        </div>
      </div>
      <p
        role="status"
        className={`text-sm empty:hidden ${notice?.ok === false ? "text-loss" : "text-gain"}`}
      >
        {notice?.text ?? ""}
        {notice?.undo && (
          <button
            type="button"
            disabled={busy}
            onClick={() => void undo(notice.undo ?? [])}
            className={`${ROW_LINK} ml-1`}
          >
            Desfazer
          </button>
        )}
        {notice?.similar && (
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              const { id, category } = notice.similar ?? { id: "", category: "" };
              void run(async () => {
                const { recategorized } = await api.createRuleFrom(id, category);
                return recategorized;
              }).then((ok) => {
                if (ok) setNotice({ ok: true, text: "Regra criada: vale para os parecidos." });
              });
            }}
            className={ROW_LINK}
          >
            Usar a categoria nos parecidos
          </button>
        )}
      </p>
      {review && data && (
        <>
          <ReviewHead
            data={data}
            guesses={guesses}
            busy={busy}
            onStart={() => setOpen({ kind: "queue", id: null, done: NONE })}
            onAccept={(found) => void run(() => api.acceptGuesses(found))}
            onMonth={onMonth}
          />
          <RepeatedCard
            key={`repeated-${month}-${version}`}
            month={month}
            hidden={hidden}
            busy={busy}
            run={run}
          />
          <ForeignTaxCard
            key={`iof-${month}-${version}`}
            month={month}
            hidden={hidden}
            busy={busy}
            run={run}
          />
          <SavingsCard month={month} hidden={hidden} busy={busy} run={run} />
        </>
      )}
      {/* Quem veio de um gráfico quer ver a lista: os recorrentes voltam ao limpar o filtro. */}
      {!review && !(start && Object.keys(start).length > 0 && hasFilter(filters)) && (
        <RecurringEntries
          key={version}
          month={month}
          accounts={accounts}
          categories={categories}
          hidden={hidden}
          onPosted={refresh}
          onModelsChanged={onRecurringChanged}
        />
      )}
      <div className="flex flex-wrap items-center gap-2">
        <input
          type="search"
          aria-label="Buscar nome, subcategoria, pessoa, etiqueta ou valor"
          value={filters.q}
          maxLength={60}
          onChange={(e) => setFilters({ ...chosen, q: e.target.value })}
          className={`${FIELD} sm:w-56`}
          placeholder="Nome, pessoa ou valor"
        />
        {!review && (
          <select
            aria-label="Período"
            value={filters.year ? "year" : "month"}
            onChange={(e) => setFilters({ ...chosen, year: e.target.value === "year" })}
            className={PICK}
          >
            <option value="month">Só o mês</option>
            <option value="year">{month.slice(0, 4)} inteiro</option>
          </select>
        )}
        <select
          aria-label="Entradas ou saídas"
          value={filters.way ?? ""}
          onChange={(e) => {
            const way = e.target.value;
            const kind = KIND_OF[way];
            // A categoria do outro tipo não teria nada a mostrar.
            const other = categories.some(
              (c) => c.id === chosen.category && kind !== undefined && c.kind !== kind,
            );
            setFilters({
              ...chosen,
              way: way === "in" || way === "out" ? way : undefined,
              category: other ? "" : chosen.category,
              subcategory: other ? undefined : chosen.subcategory,
            });
          }}
          className={PICK}
        >
          <option value="">Entradas e saídas</option>
          <option value="in">Só entradas</option>
          <option value="out">Só saídas</option>
        </select>
        {banks.length > 1 && (
          <select
            aria-label="Banco"
            value={filters.bank ?? ""}
            onChange={(e) => {
              const bank = e.target.value || undefined;
              // A conta de outro banco não teria nada a mostrar.
              const other = bank !== undefined && bankOf.get(chosen.account) !== bank;
              setFilters({ ...chosen, bank, account: other ? "" : chosen.account });
            }}
            className={PICK}
          >
            <option value="">Todos os bancos</option>
            {banks.map((bank) => (
              <option key={bank} value={bank}>
                {institutionLabel(bank)}
              </option>
            ))}
          </select>
        )}
        {accounts.length > 1 && (
          <select
            aria-label="Conta"
            value={filters.account}
            onChange={(e) => setFilters({ ...chosen, account: e.target.value })}
            className={PICK}
          >
            <option value="">Todas as contas</option>
            {accounts
              .filter((a) => !filters.bank || a.institution === filters.bank)
              .map((a) => (
                <option key={a.id} value={a.id}>
                  {a.name}
                </option>
              ))}
          </select>
        )}
        <select
          aria-label="Fonte"
          value={filters.source ?? ""}
          onChange={(e) =>
            setFilters({
              ...chosen,
              source: SOURCES.find((source) => source.value === e.target.value)?.value,
            })
          }
          className={PICK}
        >
          <option value="">Todas as fontes</option>
          {SOURCES.map((source) => (
            <option key={source.value} value={source.value}>
              {source.label}
            </option>
          ))}
        </select>
        {!review && (
          <>
            <select
              aria-label="Categoria"
              value={filters.category}
              onChange={(e) =>
                setFilters({ ...chosen, category: e.target.value, subcategory: undefined })
              }
              className={PICK}
            >
              <option value="">Todas as categorias</option>
              <option value="none">Sem categoria</option>
              <CategoryOptions
                categories={categories}
                kind={KIND_OF[filters.way ?? ""]}
                keep={filters.category}
              />
            </select>
            {inCategory.length > 0 && (
              <select
                aria-label="Subcategoria"
                value={filters.subcategory ?? ""}
                onChange={(e) =>
                  setFilters({ ...chosen, subcategory: e.target.value || undefined })
                }
                className={PICK}
              >
                <option value="">Todas as subcategorias</option>
                {inCategory.map((sub) => (
                  <option key={sub.id} value={sub.id}>
                    {sub.name}
                  </option>
                ))}
              </select>
            )}
            <label className="flex min-h-11 items-center gap-2 px-1 text-sm">
              <input
                type="checkbox"
                checked={chosen.pending}
                onChange={(e) => setFilters({ ...chosen, pending: e.target.checked })}
                className="accent-brand size-4"
              />
              Só os não conferidos
            </label>
            {!table && (
              <select
                aria-label="Separar por"
                value={order}
                onChange={(e) => setOrder(e.target.value === "category" ? "category" : "day")}
                className={PICK}
              >
                <option value="day">Por dia</option>
                <option value="category">Por categoria</option>
              </select>
            )}
          </>
        )}
      </div>

      <MoreFilters
        filters={filters}
        people={everyone}
        onChange={(patch) => setFilters({ ...chosen, ...patch })}
      />

      {filters.day && (
        <button
          type="button"
          onClick={() => setFilters({ ...chosen, day: undefined })}
          className={`${CHIP} bg-mist self-start`}
        >
          Só {formatDate(filters.day)} <span aria-hidden="true">✕</span>
          <span className="sr-only">: ver o mês todo</span>
        </button>
      )}

      {!review && (
        <SavedFilters
          current={filters}
          onApply={(next) => {
            // A conta ou a categoria guardada pode ter sido apagada depois.
            const category =
              next.category === "none" || categories.some((c) => c.id === next.category);
            setFilters({
              ...next,
              account: names.has(next.account) ? next.account : "",
              category: category ? next.category : "",
              bank: next.bank && banks.includes(next.bank) ? next.bank : undefined,
              subcategory: subcategories.some((sub) => sub.id === next.subcategory)
                ? next.subcategory
                : undefined,
            });
          }}
        />
      )}

      {state.kind === "loading" && (
        <div role="status" className="bg-surface h-40 animate-pulse rounded-2xl">
          <span className="sr-only">Carregando os lançamentos…</span>
        </div>
      )}
      {state.kind === "error" && (
        <LoadError message={state.message} onRetry={review ? waiting.reload : list.reload} />
      )}
      {state.kind === "ready" &&
        (shown.length === 0 ? (
          review ? (
            hasFilter(filters) && (
              <p className="text-muted text-sm">Nada para resolver com esses filtros.</p>
            )
          ) : (
            <EmptyList
              noAccount={active.length === 0}
              filtered={hasFilter(filters)}
              onClear={() => setFilters({ ...NO_FILTERS, year: filters.year })}
              onNew={() => setOpen({ kind: "new" })}
              onOpen={onOpen}
            />
          )
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-sm">
              <p role="status">
                {count(shown.length, "lançamento", "lançamentos")}
                {totals(shown).map((total) => (
                  <span key={total.currency} className="text-muted">
                    {" "}
                    · na conta, saiu {formatMoney(total.out, total.currency, hidden)} e entrou{" "}
                    {formatMoney(total.in, total.currency, hidden)}
                  </span>
                ))}
              </p>
              <div className="flex flex-wrap items-center gap-x-4">
                {wide && (
                  <Segmented
                    label="Como mostrar"
                    value={table ? "table" : "list"}
                    onChange={(value) => {
                      setPicked(null);
                      keepView({ table: value === "table" });
                    }}
                    options={[
                      { value: "list", label: "Lista" },
                      { value: "table", label: "Tabela" },
                    ]}
                  />
                )}
                {table ? (
                  <button type="button" onClick={() => setPicking(true)} className={ROW_LINK}>
                    Colunas
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={() => setPicked(picked ? null : new Set())}
                    className={ROW_LINK}
                  >
                    {picked ? "Cancelar" : "Mudar vários"}
                  </button>
                )}
                {!review && (
                  <button type="button" disabled={hidden} onClick={download} className={ROW_LINK}>
                    Baixar CSV
                  </button>
                )}
              </div>
            </div>
            {!review && (
              <>
                <p className="text-muted -mt-3 text-xs">
                  É o movimento da conta: inclui caixinha, transferências e devoluções. O que é
                  renda e gasto de verdade está no Resumo.
                </p>
                <EntryInsights
                  items={matching}
                  filters={filters}
                  month={month}
                  accounts={accounts}
                  categories={categories}
                  subcategories={subcategories}
                  hidden={hidden}
                  keep={keep}
                  onFilter={(patch) => setFilters({ ...chosen, ...patch })}
                  onPath={() => onOpen("summary")}
                />
              </>
            )}
            {table && marked.length > 0 && (
              <MarkedBar
                items={marked}
                hidden={hidden}
                busy={busy}
                hints={review ? hints : null}
                onChange={() => setBulk(true)}
                onLink={link}
                onCheck={() => void change(marked, { reconciled: true })}
                onAccept={accept}
                onClear={() => setPicked(null)}
              />
            )}
            {wayList.state.kind === "error" && (
              <LoadError message={wayList.state.message} onRetry={wayList.reload} />
            )}
            {table && links.state.kind === "error" && (
              <LoadError message={links.state.message} onRetry={links.reload} />
            )}
            {!table && picked && (
              <div
                role="group"
                aria-label="Mudar vários"
                className="bg-surface border-line sticky top-20 z-10 flex flex-wrap items-center gap-3 rounded-2xl border p-3 text-sm shadow-sm"
              >
                <p role="status" className="min-w-0 flex-1 basis-20 font-medium">
                  {marked.length === 0
                    ? "Marque os que quer mudar"
                    : count(marked.length, "marcado", "marcados")}
                </p>
                <button
                  type="button"
                  onClick={() =>
                    setPicked(
                      marked.length === shown.length ? new Set() : new Set(shown.map((i) => i.id)),
                    )
                  }
                  className={ROW_LINK}
                >
                  {marked.length === shown.length ? "Desmarcar todos" : `Marcar os ${shown.length}`}
                </button>
                <button
                  type="button"
                  disabled={marked.length === 0 || marked.length > MAX_BULK}
                  onClick={() => setBulk(true)}
                  className={BTN_PRIMARY}
                >
                  Mudar
                </button>
                {marked.length > MAX_BULK && (
                  <p className="text-muted w-full">Até {MAX_BULK} de cada vez: filtre antes.</p>
                )}
              </div>
            )}
            {table ? (
              <EntryTable
                items={shown.slice(0, limit)}
                columns={columns}
                sort={view.sort}
                onSort={(sort) => keepView({ sort })}
                context={context}
                hidden={hidden}
                busy={busy}
                marked={picked ?? NONE}
                onMark={mark}
                onMarkAll={() => {
                  const ids = shown.slice(0, limit).map((item) => item.id);
                  setPicked(ids.every((id) => picked?.has(id)) ? null : new Set(ids));
                }}
                onOpen={(id, links) => setOpen({ kind: "one", id, links })}
                onEdit={(item, patch) => void edit(item, patch)}
                onRemind={(item, text) => void remind(item, text)}
                hints={review ? hints : null}
                onAccept={(item, hint) => void accept([{ item, hint }])}
              />
            ) : (
              <div className="bg-surface rounded-2xl">
                {groups.map(({ key, title, info, items }) => (
                  <section key={key} aria-label={title}>
                    <h2 className="border-line text-muted bg-surface sticky top-16 z-[5] flex justify-between gap-4 rounded-t-2xl border-b px-4 pt-4 pb-1.5 text-sm font-medium sm:top-18 sm:px-5">
                      <span className="min-w-0 break-words">{title}</span>
                      {info && <span className="shrink-0 tabular-nums">{info}</span>}
                    </h2>
                    <ul className="divide-line divide-y">{items.map(row)}</ul>
                  </section>
                ))}
              </div>
            )}
            {shown.length > limit && (
              <>
                <p className="text-muted text-center text-xs" aria-live="polite">
                  Mostrando {limit} de {shown.length}
                </p>
                <ShowMore
                  remaining={remaining(shown.length, limit)}
                  onClick={() => setPaging(showMore(paging, scope))}
                />
              </>
            )}
          </>
        ))}

      {review && data && (
        <>
          {box.state.kind === "ready" && (
            <BoxUsesCard data={box.state.data} hidden={hidden} busy={busy} run={run} />
          )}
          <MonthIncome
            month={month}
            rows={monthMoney(data, looseIncome(data, cards), categories)}
            hidden={hidden}
          />
          <Receivables
            items={data.receivable}
            hidden={hidden}
            onOpen={() => onOpen("receivables")}
          />
          <LinkedReimbursements
            items={data.reimbursements}
            hidden={hidden}
            busy={busy}
            run={run}
            onEdit={(id) => setOpen({ kind: "one", id, links: true })}
          />
        </>
      )}
      {!review && (
        <>
          <TagLimits version={version} hidden={hidden} />
          <TagTotals year={Number(month.slice(0, 4))} version={version} hidden={hidden} />
        </>
      )}

      <Modal
        open={open !== null && (open.kind === "new" || editing !== null)}
        onClose={() => setOpen(null)}
        title={open?.kind === "new" ? "Novo lançamento" : "Lançamento"}
        large
      >
        {open !== null && (open.kind === "new" || editing !== null) && (
          <RevealGate hidden={hidden && open.kind !== "new"}>
            {open.kind === "queue" && (
              <QueueStep
                key={`fila-${editing}`} // a do formulário, ao lado, já é o id
                left={pending.size}
                onSkip={() => setOpen({ ...open, id: null })}
                onYes={
                  current && hint && !busy
                    ? () =>
                        void run(() => acceptHint(current, hint)).then((ok) => {
                          if (ok) next?.();
                        })
                    : undefined
                }
              />
            )}
            {current && hint && !(hint.kind === "category" && hint.guess.category_id) && (
              <HintNote
                item={current}
                hint={hint}
                accountName={accountName}
                hidden={false}
                busy={busy}
                onYes={() =>
                  void run(() => acceptHint(current, hint)).then((ok) => {
                    if (!ok) return;
                    if (next) next();
                    else setOpen(null);
                  })
                }
              />
            )}
            {notice?.ok === false && (
              <p role="alert" className="text-loss text-sm">
                {notice.text}
              </p>
            )}
            <EntryEditor
              key={editing ?? "new"}
              id={editing}
              showLinks={open.kind === "one" && open.links}
              guess={hint?.kind === "category" ? hint.guess.category_id : null}
              accounts={editing === null ? active : accounts}
              categories={categories}
              onChanged={refresh}
              onClose={() => setOpen(null)}
              onSettle={(item) => {
                setOpen(null);
                setSettling({
                  body: { income_id: item.id },
                  title: `${entryOf(item).name}, em ${formatDate(item.posted_on)}`,
                  amount: leftOf(item),
                  who: null,
                });
              }}
              onNext={next}
            />
          </RevealGate>
        )}
      </Modal>
      <Modal
        open={settling !== null}
        onClose={() => setSettling(null)}
        title="O que este dinheiro paga?"
      >
        {settling && (
          <SettlePanel
            source={settling}
            onDone={async (text) => {
              await refresh();
              setSettling(null);
              setPicked(null);
              setNotice({ ok: true, text });
            }}
          />
        )}
      </Modal>
      <Modal open={clearing} onClose={() => setClearing(false)} title="Limpar vínculos do mês">
        {clearing && (
          <ClearLinks
            month={month}
            onDone={async (text) => {
              await refresh();
              setClearing(false);
              setPicked(null);
              setNotice({ ok: true, text });
            }}
          />
        )}
      </Modal>
      <Modal open={linking !== null} onClose={() => setLinking(null)} title="Ligar os marcados">
        {linking && (
          <RevealGate hidden={hidden}>
            <LinkMarked
              plan={linking}
              onDone={async (text) => {
                await refresh();
                setLinking(null);
                setPicked(null);
                setNotice({ ok: true, text });
              }}
            />
          </RevealGate>
        )}
      </Modal>
      <Modal open={picking} onClose={() => setPicking(false)} title="Colunas da tabela">
        <ColumnPicker
          columns={view.columns}
          onChange={(columns) => keepView({ columns })}
          onClose={() => setPicking(false)}
        />
      </Modal>
      <Modal open={bulk} onClose={() => setBulk(false)} title="Mudar vários">
        {bulk && (
          <BulkEdit
            items={marked}
            accounts={accounts}
            categories={categories}
            onSaved={async (canUndo) => {
              const old = canUndo ? marked.map(fieldsOf) : undefined;
              const text = changedText(marked.length);
              await refresh();
              setBulk(false);
              setPicked(null);
              setNotice({ ok: true, text, undo: old });
            }}
          />
        )}
      </Modal>
    </div>
  );
}

const changedText = (n: number) => `${count(n, "lançamento mudado", "lançamentos mudados")}.`;

/** Os marcados: a soma na hora e o que dá para fazer com todos. */
function MarkedBar({
  items,
  hidden,
  busy,
  hints,
  onChange,
  onLink,
  onCheck,
  onAccept,
  onClear,
}: {
  items: api.FinanceTransaction[];
  hidden: boolean;
  busy: boolean;
  hints: ReadonlyMap<string, Hint> | null;
  onChange: () => void;
  onLink: () => void;
  onCheck: () => void;
  onAccept: (found: { item: api.FinanceTransaction; hint: Hint }[]) => void;
  onClear: () => void;
}) {
  const known = items.flatMap((item) => {
    const hint = hints?.get(item.id);
    return hint ? [{ item, hint }] : [];
  });
  const many = items.length > MAX_BULK;
  return (
    <div
      role="group"
      aria-label="Marcados"
      className="bg-surface border-line sticky top-20 z-10 flex flex-wrap items-center gap-x-4 gap-y-2 rounded-2xl border p-3 text-sm shadow-sm"
    >
      <div role="status" className="min-w-0 flex-1 basis-64">
        <p className="font-medium">{count(items.length, "marcado", "marcados")}</p>
        {markedSums(items).map((sum) => (
          <p key={sum.currency} className="text-muted tabular-nums">
            {[
              `saiu ${formatMoney(sum.out, sum.currency, hidden)}`,
              `entrou ${formatMoney(sum.in, sum.currency, hidden)}`,
              `minha parte ${formatMoney(sum.mine, sum.currency, hidden)}`,
              `terceiros ${formatMoney(sum.others, sum.currency, hidden)}`,
            ].join(" · ")}
          </p>
        ))}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {known.length > 0 && (
          <button
            type="button"
            disabled={busy}
            onClick={() => onAccept(known)}
            className={BTN_PRIMARY}
          >
            Aceitar {count(known.length, "sugestão", "sugestões")}
          </button>
        )}
        <button type="button" disabled={busy || many} onClick={onChange} className={BTN_SECONDARY}>
          Categoria, pessoa e mais
        </button>
        <button type="button" disabled={busy} onClick={onLink} className={BTN_SECONDARY}>
          Ligar
        </button>
        <button type="button" disabled={busy || many} onClick={onCheck} className={BTN_SECONDARY}>
          Conferido
        </button>
        <button type="button" onClick={onClear} className={ROW_LINK}>
          Desmarcar
        </button>
      </div>
      {many && <p className="text-muted w-full">Até {MAX_BULK} de cada vez: filtre antes.</p>}
    </div>
  );
}

/** Onde a pessoa está na fila; a cada um, o foco volta para o começo da janela. */
function QueueStep({
  left,
  onSkip,
  onYes,
}: {
  left: number;
  onSkip: () => void;
  /** Aceitar o que o app acha; sem isto, não há sugestão. */
  onYes?: () => void;
}) {
  const start = useRef<HTMLParagraphElement>(null);
  useEffect(() => start.current?.focus(), []);
  useEffect(() => {
    const press = (event: KeyboardEvent) => {
      if (!event.altKey || event.ctrlKey || event.metaKey) return;
      const act = { p: onSkip, s: onYes }[event.key.toLowerCase()];
      if (!act) return;
      event.preventDefault();
      act();
    };
    window.addEventListener("keydown", press);
    return () => window.removeEventListener("keydown", press);
  }, [onSkip, onYes]);
  return (
    <div className="flex items-center justify-between gap-3 text-sm">
      <p ref={start} tabIndex={-1} className="text-muted outline-none">
        {left === 1 ? "Falta 1" : `Faltam ${left}`} para resolver
        <span className="max-sm:hidden"> · Alt+S aceita a sugestão, Alt+P pula</span>
      </p>
      <button type="button" onClick={onSkip} className={ROW_LINK}>
        Pular este
      </button>
    </div>
  );
}

/** Por que a lista está vazia (sem conta, filtro ou mês sem nada) e o que fazer. */
function EmptyList({
  noAccount,
  filtered,
  onClear,
  onNew,
  onOpen,
}: {
  noAccount: boolean;
  filtered: boolean;
  onClear: () => void;
  onNew: () => void;
  onOpen: (tab: TabName) => void;
}) {
  const action = "text-brand font-semibold hover:underline";
  return (
    <div className={`${CARD} items-start text-sm`}>
      <p className="text-muted">
        {noAccount
          ? "Ainda não há conta cadastrada: os lançamentos entram numa conta."
          : filtered
            ? "Nada neste período com esses filtros."
            : "Nenhum lançamento neste mês. Confira o mês acima, importe o extrato ou lance à mão."}
      </p>
      <div className="flex flex-wrap gap-4">
        {noAccount ? (
          <button type="button" className={action} onClick={() => onOpen("accounts")}>
            Cadastrar conta
          </button>
        ) : filtered ? (
          <button type="button" className={action} onClick={onClear}>
            Limpar filtros
          </button>
        ) : (
          <>
            <button type="button" className={action} onClick={() => onOpen("import")}>
              Importar extrato
            </button>
            <button type="button" className={action} onClick={onNew}>
              Lançar à mão
            </button>
          </>
        )}
      </div>
    </div>
  );
}
