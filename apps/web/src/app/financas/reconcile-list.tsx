"use client";

import { useId, useState } from "react";

import { Modal } from "@/components/modal";
import { Segmented } from "@/components/segmented";
import { ShowMore } from "@/components/show-more";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD,
  ROW_ACTION,
  ROW_LINK,
} from "@/components/ui";
import * as api from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import type { FinanceCategory } from "@/lib/finance";
import { formatDate, formatMoney, formatMonthLong } from "@/lib/format";
import { firstPage, limitFor, remaining, showMore } from "@/lib/paging";
import { count } from "@/lib/plural";
import {
  byCategory,
  filterTransactions,
  leftOf,
  missingOf,
  nextPending,
  NO_CATEGORY,
  ownOf,
  type ReconcileFilter,
  transferPair,
  whatIs,
} from "@/lib/reconcile";

import { ResolvePanel, type Run, SignedMoney } from "./resolve-panel";
import { TransactionForm } from "./transaction-form";

/** A janela aberta: uma transação só, ou a fila das que faltam. */
type Open = { id: string; queue: boolean } | "new" | null;

/** Todas as transações do mês, de todas as contas e cartões, e o que falta resolver. */
export function AllTransactions({
  data,
  fromBox,
  accounts,
  categories,
  hidden,
  busy,
  error,
  run,
  onMonth,
}: {
  data: api.Reconciliation;
  /** As compras ligadas a um resgate da caixinha. */
  fromBox: ReadonlySet<string>;
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  busy: boolean;
  error: string | null;
  run: Run;
  onMonth: (month: string) => void;
}) {
  const key = useId();
  const pending = new Set(data.pending);
  const [filter, setFilter] = useState<ReconcileFilter>({
    show: pending.size > 0 ? "pending" : "all",
    account: "",
    search: "",
  });
  const [order, setOrder] = useState<"category" | "date">("category");
  const [open, setOpen] = useState<Open>(null);
  const [skipped, setSkipped] = useState<ReadonlySet<string>>(new Set());
  const scope = `${order}|${filter.show}|${filter.account}|${filter.search}`;
  const [paging, setPaging] = useState(() => firstPage(scope));
  const total = data.transactions.length;
  const byId = new Map(categories.map((c) => [c.id, c]));
  const matching = filterTransactions(data.transactions, pending, filter);
  const groups = byCategory(matching, byId);
  const found = order === "category" ? groups.flatMap((group) => group.items) : matching;
  // O total é da categoria inteira, também quando a lista mostra só o começo dela.
  const groupInfo = new Map(
    groups.map(({ name, items, totals }) => [
      name,
      [
        count(items.length, "transação", "transações"),
        // Sem categoria, a soma misturaria entradas e saídas que não têm relação.
        ...(name === NO_CATEGORY
          ? []
          : totals.map((t) => formatMoney(t.total, t.currency, hidden))),
      ].join(" · "),
    ]),
  );
  const shown = found.slice(0, limitFor(paging, scope));
  const left = remaining(found.length, shown.length);
  const used = accounts.filter((a) => data.transactions.some((t) => t.account_id === a.id));
  const active = accounts.filter((a) => !a.archived);
  const suggested = new Map(data.suggestions.map((s) => [s.income_id, s.expense]));
  // Com outra pergunta na linha (devolução, transferência), a categoria não é a dúvida.
  const guesses = new Map(
    data.guesses
      .filter((g) => {
        const item = data.transactions.find((t) => t.id === g.transaction_id);
        return item && !suggested.has(item.id) && !transferPair(item, data.transactions);
      })
      .map((g) => [g.transaction_id, g]),
  );
  const current =
    open === null || open === "new" ? undefined : data.transactions.find((t) => t.id === open.id);
  const inQueue = open !== null && open !== "new" && open.queue;

  function start() {
    const first = nextPending(data.transactions, pending, new Set());
    setSkipped(new Set());
    if (first) setOpen({ id: first.id, queue: true });
  }

  /** Depois de resolver ou pular: a próxima da fila, ou fecha. */
  function advance(done: ReadonlySet<string>) {
    const next = inQueue ? nextPending(data.transactions, pending, done) : null;
    setOpen(next ? { id: next.id, queue: true } : null);
  }

  const row = (item: api.FinanceTransaction, group: string) => (
    <TransactionRow
      key={item.id}
      item={item}
      what={whatIs(item, pending, byId)}
      group={group}
      account={accounts.find((a) => a.id === item.account_id)?.name}
      suggestion={pending.has(item.id) ? (suggested.get(item.id) ?? null) : null}
      hidden={hidden}
      busy={busy}
      guess={guesses.get(item.id) ?? null}
      fromBox={fromBox.has(item.id)}
      onGuess={(guess) => void run(() => api.acceptGuesses([guess]))}
      onAccept={(expense) => void run(() => api.linkReimbursement(expense.id, item.id, null))}
      onOpen={() => setOpen({ id: item.id, queue: false })}
    />
  );

  return (
    <section aria-labelledby={key} className={CARD}>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 id={key} className={CARD_TITLE}>
          Transações do mês
        </h2>
        <div className="flex flex-wrap gap-2 max-sm:w-full">
          {active.length > 0 && (
            <button
              type="button"
              onClick={() => setOpen("new")}
              className={`${BTN_SECONDARY} max-sm:order-last max-sm:w-full`}
            >
              Novo lançamento
            </button>
          )}
          {pending.size > 0 && (
            <button type="button" onClick={start} className={`${BTN_PRIMARY} max-sm:w-full`}>
              Resolver uma por uma
            </button>
          )}
        </div>
      </div>
      {total === 0 ? (
        <p className="text-muted text-sm">
          Nenhuma transação neste mês. Importe o extrato em Configurar → Importar extrato, ou crie
          um lançamento.
        </p>
      ) : (
        <>
          <div className="flex flex-col gap-2">
            <p role="status" className="text-sm">
              {pending.size === 0 ? (
                <strong className="font-semibold">Tudo conciliado neste mês.</strong>
              ) : (
                <>
                  <strong className="font-semibold">
                    {pending.size === 1 ? "Falta 1" : `Faltam ${pending.size}`}
                  </strong>{" "}
                  de {count(total, "transação", "transações")}
                </>
              )}
            </p>
            <div aria-hidden="true" className="bg-mist h-2 overflow-hidden rounded-full">
              <div
                className="bg-brand h-full rounded-full"
                style={{ width: `${((total - pending.size) / total) * 100}%` }}
              />
            </div>
          </div>
          <GuessNote
            guesses={[...guesses.values()]}
            busy={busy}
            onAccept={(all) => void run(() => api.acceptGuesses(all))}
          />
          <OtherMonths items={data.other_months} onMonth={onMonth} />
          <div className="flex flex-wrap items-end gap-3">
            <Segmented
              label="Quais transações mostrar"
              value={filter.show}
              onChange={(show) => setFilter({ ...filter, show })}
              options={[
                { value: "pending", label: "Falta resolver" },
                { value: "in", label: "Entradas" },
                { value: "out", label: "Saídas" },
                { value: "all", label: "Todas" },
              ]}
            />
            <input
              type="search"
              aria-label="Buscar por nome ou valor"
              value={filter.search}
              onChange={(e) => setFilter({ ...filter, search: e.target.value })}
              placeholder="Buscar nome ou valor"
              className={`${FIELD} sm:w-56`}
            />
            <div className="flex w-full gap-3 sm:w-auto">
              <select
                aria-label="Separar por"
                value={order}
                onChange={(e) => setOrder(e.target.value === "date" ? "date" : "category")}
                className={`${FIELD} min-w-0 sm:w-44`}
              >
                <option value="category">Por categoria</option>
                <option value="date">Por data</option>
              </select>
              {used.length > 1 && (
                <select
                  aria-label="Conta ou cartão"
                  value={filter.account}
                  onChange={(e) => setFilter({ ...filter, account: e.target.value })}
                  className={`${FIELD} min-w-0 sm:w-48`}
                >
                  <option value="">Todas as contas</option>
                  {used.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.name}
                    </option>
                  ))}
                </select>
              )}
            </div>
          </div>
          {shown.length === 0 ? (
            <p className="text-muted text-sm">
              {filter.show === "pending" && filter.account === "" && filter.search.trim() === ""
                ? "Nada para resolver aqui."
                : "Nenhuma transação com esses filtros."}
            </p>
          ) : (
            <div className="flex flex-col gap-6">
              {(order === "category" ? byCategory(shown, byId) : [{ name: "", items: shown }]).map(
                (group) => (
                  <div key={group.name}>
                    {group.name !== "" && (
                      <div className="border-line flex items-baseline justify-between gap-4 border-b pb-2">
                        <h3 className="min-w-0 text-sm font-semibold break-words">{group.name}</h3>
                        <p className="text-muted shrink-0 text-right text-sm tabular-nums">
                          {groupInfo.get(group.name)}
                        </p>
                      </div>
                    )}
                    <ul className="divide-line divide-y">
                      {group.items.map((item) => row(item, group.name))}
                    </ul>
                  </div>
                ),
              )}
            </div>
          )}
          {left > 0 && (
            <ShowMore remaining={left} onClick={() => setPaging(showMore(paging, scope))} />
          )}
        </>
      )}

      <Modal
        open={open === "new" || current !== undefined}
        onClose={() => setOpen(null)}
        title={
          open === "new"
            ? "Novo lançamento"
            : inQueue
              ? `Conciliar: ${pending.size === 1 ? "falta 1" : `faltam ${pending.size}`}`
              : "Conciliar"
        }
      >
        {open === "new" && (
          <TransactionForm
            saved={null}
            accounts={active}
            categories={categories}
            onSaved={async () => {
              setOpen(null);
              await run(async () => undefined);
            }}
          />
        )}
        {current && (
          <>
            <ResolvePanel
              key={`${current.id}-${current.reimbursed}`}
              item={current}
              account={accounts.find((a) => a.id === current.account_id)}
              accounts={accounts}
              categories={categories}
              pair={transferPair(current, data.transactions)}
              suggestion={pending.has(current.id) ? (suggested.get(current.id) ?? null) : null}
              guess={guesses.get(current.id) ?? null}
              onRename={run}
              links={data.reimbursements.filter(
                (r) => r.income.id === current.id || r.expense.id === current.id,
              )}
              hidden={hidden}
              busy={busy}
              onAnswer={async (action) => {
                const ok = await run(action);
                if (ok) advance(new Set([...skipped, current.id]));
                return ok;
              }}
            />
            <p role="alert" className="text-loss text-sm empty:hidden">
              {error ?? ""}
            </p>
            {inQueue && (
              <button
                type="button"
                disabled={busy}
                onClick={() => {
                  const done = new Set([...skipped, current.id]);
                  setSkipped(done);
                  advance(done);
                }}
                className={`${ROW_LINK} self-start`}
              >
                Pular esta
              </button>
            )}
          </>
        )}
      </Modal>
    </section>
  );
}

/** Aceitar de uma vez as categorias que o app reconheceu, com o que ele vai fazer à vista. */
export function GuessNote({
  guesses,
  busy,
  onAccept,
}: {
  guesses: api.CategoryGuess[];
  busy: boolean;
  onAccept: (guesses: api.CategoryGuess[]) => void;
}) {
  if (guesses.length < 2) return null;
  const names = [...new Set(guesses.map((g) => g.name))].map((name) => ({
    name,
    size: guesses.filter((g) => g.name === name).length,
  }));
  names.sort((a, b) => b.size - a.size || a.name.localeCompare(b.name, "pt-BR"));
  return (
    <div className="bg-mist flex flex-wrap items-center justify-between gap-3 rounded-xl p-4 text-sm">
      <p className="min-w-0 flex-1 basis-64">
        <strong className="font-semibold">
          O app reconheceu a categoria de {guesses.length} transações.
        </strong>{" "}
        {names.map((n) => `${n.name} (${n.size})`).join(", ")}.
      </p>
      <button
        type="button"
        disabled={busy}
        onClick={() => onAccept(guesses)}
        className={`${BTN_SECONDARY} bg-surface`}
      >
        Aceitar as {guesses.length}
      </button>
    </div>
  );
}

/** Atalhos para os meses, passados ou futuros, que ainda têm o que resolver. */
export function OtherMonths({
  items,
  onMonth,
}: {
  items: api.Reconciliation["other_months"];
  onMonth: (month: string) => void;
}) {
  const [all, setAll] = useState(false);
  if (items.length === 0) return null;
  const newest = [...items].reverse();
  const shown = all ? newest : newest.slice(0, 4);
  return (
    <div className="flex flex-wrap items-center gap-2 text-sm">
      <span className="text-muted">Falta resolver também em</span>
      {shown.map(({ month, count: waiting }) => (
        <button key={month} type="button" onClick={() => onMonth(month)} className={ROW_ACTION}>
          {formatMonthLong(month)} ({waiting})
        </button>
      ))}
      {newest.length > shown.length && (
        <button type="button" onClick={() => setAll(true)} className={ROW_LINK}>
          Mais {count(newest.length - shown.length, "mês", "meses")}
        </button>
      )}
    </div>
  );
}

function TransactionRow({
  item,
  what,
  group,
  account,
  suggestion,
  guess,
  fromBox,
  hidden,
  busy,
  onGuess,
  onAccept,
  onOpen,
}: {
  item: api.FinanceTransaction;
  /** `null`: falta dizer o que é. */
  what: string | null;
  /** O título acima da linha: não repete a categoria. */
  group: string;
  account: string | undefined;
  suggestion: api.FinanceTransaction | null;
  guess: api.CategoryGuess | null;
  fromBox: boolean;
  hidden: boolean;
  busy: boolean;
  onGuess: (guess: api.CategoryGuess) => void;
  onAccept: (expense: api.FinanceTransaction) => void;
  onOpen: () => void;
}) {
  const out = item.amount.startsWith("-");
  const money = (value: string) => formatMoney(value, item.currency, hidden);
  const { name, how } = entryOf(item);
  const extra =
    item.own_share !== null
      ? `Sua parte: ${money(ownOf(item))}${
          missingOf(item) === "0.00" ? "" : ` · falta receber ${money(missingOf(item))}`
        }`
      : item.reimbursed === "0.00"
        ? null
        : out
          ? `Devolveram ${money(item.reimbursed)} · sua parte: ${money(leftOf(item))}`
          : leftOf(item) === "0.00"
            ? null
            : `${money(item.reimbursed)} de devolução · sobram ${money(leftOf(item))}`;
  return (
    <li className="flex flex-col gap-2 py-3">
      <div className="flex items-center gap-3 sm:gap-4">
        <div className="min-w-0 flex-1">
          <p className="font-medium break-words">{name}</p>
          <p className="text-muted text-sm">
            {[formatDate(item.posted_on), how, account].filter(Boolean).join(" · ")}
          </p>
          {what !== null && what !== group && <p className="text-muted text-sm">{what}</p>}
          {extra && <p className="text-sm">{extra}</p>}
          {fromBox && <p className="text-muted text-sm">Pago com a caixinha</p>}
          {extra && what === null && out && (
            <p className="text-warn-ink text-sm">Falta a categoria da sua parte</p>
          )}
        </div>
        <div className="flex shrink-0 flex-col items-end gap-1 sm:flex-row sm:items-center sm:gap-4">
          <p className={`font-semibold tabular-nums ${out ? "" : "text-gain"}`}>
            <SignedMoney item={item} hidden={hidden} />
          </p>
          <button
            type="button"
            onClick={onOpen}
            className={
              what === null
                ? `${ROW_ACTION} justify-center sm:w-20`
                : `${ROW_LINK} justify-center sm:w-20`
            }
          >
            {what === null ? "Resolver" : "Mudar"}
            <span className="sr-only"> ({name})</span>
          </button>
        </div>
      </div>
      {suggestion && (
        <div className="bg-mist flex flex-wrap items-center justify-between gap-2 rounded-xl px-3 py-2 text-sm">
          <p className="min-w-0 flex-1 basis-56 break-words">
            É a devolução de <strong>{entryOf(suggestion).name}</strong> (
            {formatDate(suggestion.posted_on)}, {money(suggestion.amount.replace("-", ""))})?
          </p>
          <button
            type="button"
            disabled={busy}
            onClick={() => onAccept(suggestion)}
            className={`${ROW_ACTION} bg-surface`}
          >
            Sim, ligar<span className="sr-only"> ({name})</span>
          </button>
        </div>
      )}
      {guess && !suggestion && (
        <div className="bg-mist flex flex-wrap items-center justify-between gap-2 rounded-xl px-3 py-2 text-sm">
          <p className="min-w-0 flex-1 basis-40 break-words">
            É <strong>{guess.name}</strong>?
            {guess.source === "history" && (
              <span className="text-muted"> Foi o que você escolheu antes.</span>
            )}
          </p>
          <button
            type="button"
            disabled={busy}
            onClick={() => onGuess(guess)}
            className={`${ROW_ACTION} bg-surface`}
          >
            Sim
            <span className="sr-only">
              , {name} é {guess.name}
            </span>
          </button>
        </div>
      )}
    </li>
  );
}
