"use client";

import { useCallback, useId, useState } from "react";

import { MoneyInput } from "@/components/number-input";
import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { RevealGate } from "@/components/reveal-gate";
import { ShowMore } from "@/components/show-more";
import { FIELD, LABEL, PRIMARY } from "@/components/trade-form";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";
import { formatDate, formatMoney } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput, todayIso } from "@/lib/forms";
import { firstPage, limitFor, remaining, showMore } from "@/lib/paging";
import { count } from "@/lib/plural";
import { leftOf, missingOf, ownOf } from "@/lib/reconcile";
import { saveFile } from "@/lib/save-file";
import {
  type Filters,
  hasFilter,
  matches,
  NO_FILTERS,
  totals,
  transactionsCsv,
} from "@/lib/transaction-filters";

import type { TabName } from "./finance-view";
import { RecurringEntries } from "./recurring-entries";
import { SavedFilters } from "./saved-filters";
import { TagTotals } from "./tag-totals";
import { TransactionMarks } from "./transaction-marks";
import { TransactionReceipts } from "./transaction-receipts";
import { CARD, ROW_LINK, ROW_QUIET } from "@/components/ui";

const SMALL =
  "border-line bg-bg focus-visible:outline-brand rounded-xl border px-2 py-1 text-sm focus-visible:outline-2";

export function TransactionsTab({
  month,
  accounts,
  categories,
  hidden,
  onChanged,
  onRecurringChanged,
  onOpen,
}: {
  month: string;
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  onChanged: () => Promise<void>;
  /** Um recorrente foi criado, editado ou apagado (as sugestões do histórico ficam velhas). */
  onRecurringChanged: () => void;
  onOpen: (tab: TabName) => void;
}) {
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [marked, setMarked] = useState(0);
  const [query, setQuery] = useState("");
  // Mês e filtros valem como "escopo": ao mudar, a lista volta à primeira página.
  const scope = [
    month,
    filters.account,
    filters.category,
    filters.q,
    filters.pending,
    filters.year,
  ].join("|");
  const [paging, setPaging] = useState(() => firstPage(scope));
  const limit = limitFor(paging, scope);
  const load = useCallback(
    () =>
      api.listFinanceTransactions({
        month,
        account_id: filters.account || undefined,
        category_id: filters.category && filters.category !== "none" ? filters.category : undefined,
        uncategorized: filters.category === "none",
        whole_year: filters.year,
      }),
    [month, filters.account, filters.category, filters.year],
  );
  const list = useResource(load);
  const [editing, setEditing] = useState<api.FinanceTransaction | "new" | null>(null);
  const names = new Map(accounts.map((a) => [a.id, a.name]));
  const active = accounts.filter((a) => !a.archived);

  const refresh = async () => {
    await Promise.all([list.reload(), onChanged()]);
  };
  const shown =
    list.state.kind === "ready" ? list.state.data.filter((i) => matches(i, filters)) : [];

  function download() {
    const kinds = new Map(categories.map((c) => [c.id, c.name]));
    const csv = transactionsCsv(shown, {
      account: (id) => names.get(id) ?? "Conta",
      category: (id) => (id === null ? "" : (kinds.get(id) ?? "")),
    });
    saveFile({
      blob: new Blob([csv], { type: "text/csv;charset=utf-8" }),
      fileName: `lancamentos-${filters.year ? month.slice(0, 4) : month}.csv`,
    });
  }

  return (
    <div className="flex flex-col gap-4">
      <RecurringEntries
        month={month}
        accounts={accounts}
        categories={categories}
        hidden={hidden}
        onPosted={refresh}
        onModelsChanged={onRecurringChanged}
      />
      <p className="text-muted text-sm">
        Entrou um reembolso, dividiu uma compra ou usou a caixinha?{" "}
        <button type="button" className={ROW_LINK} onClick={() => onOpen("reconcile")}>
          Conciliar o mês
        </button>
      </p>
      <div className="flex flex-wrap items-end gap-3">
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted">Período</span>
          <select
            value={filters.year ? "year" : "month"}
            onChange={(e) => setFilters({ ...filters, year: e.target.value === "year" })}
            className={SMALL}
          >
            <option value="month">O mês escolhido</option>
            <option value="year">{month.slice(0, 4)} inteiro</option>
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted">Conta</span>
          <select
            value={filters.account}
            onChange={(e) => setFilters({ ...filters, account: e.target.value })}
            className={SMALL}
          >
            <option value="">Todas</option>
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1 text-xs">
          <span className="text-muted">Categoria</span>
          <select
            value={filters.category}
            onChange={(e) => setFilters({ ...filters, category: e.target.value })}
            className={SMALL}
          >
            <option value="">Todas</option>
            <option value="none">Sem categoria</option>
            <CategoryOptions categories={categories} />
          </select>
        </label>
        <form
          className="flex items-end gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            setFilters({ ...filters, q: query.trim() });
          }}
        >
          <label className="flex flex-col gap-1 text-xs">
            <span className="text-muted">Buscar na descrição ou etiqueta</span>
            <input
              value={query}
              maxLength={60}
              onChange={(e) => setQuery(e.target.value)}
              className={`${SMALL} w-44`}
              placeholder="mercado, uber…"
            />
          </label>
          <button type="submit" className="text-brand text-sm font-medium hover:underline">
            Buscar
          </button>
        </form>
        <label className="flex items-center gap-1.5 py-1 text-sm">
          <input
            type="checkbox"
            checked={filters.pending}
            onChange={(e) => setFilters({ ...filters, pending: e.target.checked })}
            className="accent-brand size-4"
          />
          Só os não conferidos
        </label>
        <button
          type="button"
          onClick={() => setEditing("new")}
          disabled={active.length === 0}
          className={`${PRIMARY} ml-auto`}
        >
          Novo lançamento
        </button>
      </div>

      <SavedFilters
        current={filters}
        onApply={(next) => {
          // A conta ou a categoria guardada pode ter sido apagada depois.
          const category =
            next.category === "none" || categories.some((c) => c.id === next.category);
          setQuery(next.q);
          setFilters({
            ...next,
            account: names.has(next.account) ? next.account : "",
            category: category ? next.category : "",
          });
        }}
      />

      {list.state.kind === "loading" && (
        <div role="status" className="bg-surface h-40 animate-pulse rounded-2xl">
          <span className="sr-only">Carregando os lançamentos…</span>
        </div>
      )}
      {list.state.kind === "error" && (
        <LoadError message={list.state.message} onRetry={list.reload} />
      )}
      {list.state.kind === "ready" &&
        (shown.length === 0 ? (
          <EmptyList
            noAccount={active.length === 0}
            filtered={hasFilter(filters)}
            onClear={() => {
              setQuery("");
              setFilters({ ...NO_FILTERS, year: filters.year });
            }}
            onNew={() => setEditing("new")}
            onOpen={onOpen}
          />
        ) : (
          <>
            <div className="flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-sm">
              <p role="status">
                {count(shown.length, "lançamento", "lançamentos")}
                {totals(shown).map((total) => (
                  <span key={total.currency} className="text-muted">
                    {" "}
                    · saiu {formatMoney(total.out, total.currency, hidden)}, entrou{" "}
                    {formatMoney(total.in, total.currency, hidden)}
                  </span>
                ))}
              </p>
              <button type="button" disabled={hidden} onClick={download} className={ROW_LINK}>
                Baixar CSV
              </button>
            </div>
            <ul className="bg-surface divide-line divide-y rounded-2xl">
              {shown.slice(0, limit).map((item) => (
                <Row
                  key={item.id}
                  item={item}
                  account={names.get(item.account_id) ?? "Conta"}
                  categories={categories}
                  hidden={hidden}
                  onEdit={() => setEditing(item)}
                  onReload={list.reload}
                  onChanged={refresh}
                  onMarked={async () => {
                    await list.reload();
                    setMarked((n) => n + 1);
                  }}
                />
              ))}
            </ul>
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

      <TagTotals year={Number(month.slice(0, 4))} version={marked} hidden={hidden} />

      <Modal
        open={editing !== null}
        onClose={() => setEditing(null)}
        title={editing === "new" ? "Novo lançamento" : "Editar lançamento"}
      >
        {editing !== null && (
          <RevealGate hidden={hidden && editing !== "new"}>
            <TransactionForm
              key={editing === "new" ? "novo" : editing.id}
              saved={editing === "new" ? null : editing}
              accounts={active}
              categories={categories}
              onSaved={async () => {
                setEditing(null);
                await refresh();
              }}
            />
          </RevealGate>
        )}
      </Modal>
    </div>
  );
}

function CategoryOptions({ categories }: { categories: FinanceCategory[] }) {
  return (
    <>
      <optgroup label="Gastos">
        {categories
          .filter((c) => c.kind === "expense")
          .map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
      </optgroup>
      <optgroup label="Receitas">
        {categories
          .filter((c) => c.kind === "income")
          .map((c) => (
            <option key={c.id} value={c.id}>
              {c.name}
            </option>
          ))}
      </optgroup>
    </>
  );
}

function Amount({
  amount,
  currency,
  hidden,
}: {
  amount: string;
  currency: api.FinanceTransaction["currency"];
  hidden: boolean;
}) {
  const out = amount.startsWith("-");
  return (
    <span className={`font-semibold tabular-nums ${out ? "text-ink" : "text-gain"}`}>
      {!hidden && <span aria-hidden="true">{out ? "− " : "+ "}</span>}
      {formatMoney(out ? amount.slice(1) : amount, currency, hidden)}
      <span className="sr-only">{out ? " (saída)" : " (entrada)"}</span>
    </span>
  );
}

function Row({
  item,
  account,
  categories,
  hidden,
  onEdit,
  onReload,
  onChanged,
  onMarked,
}: {
  item: api.FinanceTransaction;
  account: string;
  categories: FinanceCategory[];
  hidden: boolean;
  onEdit: () => void;
  /** Só a lista (categoria): a linha continua montada para oferecer "aplicar a parecidos". */
  onReload: () => Promise<void>;
  /** Tudo (saldos e contagens): excluir e desfazer transferência. */
  onChanged: () => Promise<void>;
  onMarked: () => Promise<void>;
}) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);
  const [similar, setSimilar] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const selectId = useId();

  async function run(action: () => Promise<string | null>, everything = false) {
    setBusy(true);
    setMessage(null);
    try {
      const text = await action();
      if (text) setMessage({ ok: true, text });
      await (everything ? onChanged() : onReload());
    } catch (err) {
      setMessage({ ok: false, text: err instanceof Error ? err.message : "Não deu certo." });
    } finally {
      setBusy(false);
    }
  }

  const choose = (categoryId: string) =>
    run(async () => {
      await api.categorizeFinanceTransaction(item.id, { category_id: categoryId || null });
      setSimilar(categoryId || null);
      return null;
    });

  const applySimilar = (categoryId: string) =>
    run(async () => {
      const result = await api.createRuleFrom(item.id, categoryId);
      setSimilar(null);
      return `Regra criada: ${count(result.recategorized, "lançamento parecido também mudou", "lançamentos parecidos também mudaram")}.`;
    });

  return (
    <li className="flex flex-col gap-2 px-4 py-3 sm:flex-row sm:flex-wrap sm:items-center sm:gap-x-4">
      <div className="min-w-0 flex-1">
        <p className="truncate font-medium">{item.description}</p>
        <p className="text-muted text-sm">
          {formatDate(item.posted_on)} · {account}
          {item.origin === "ofx" ? " · do extrato" : " · à mão"}
          {item.note ? ` · ${item.note}` : ""}
        </p>
        {item.own_share !== null && (
          <p className="text-muted text-sm">
            Dividido: contam {formatMoney(ownOf(item), item.currency, hidden)}
            {missingOf(item) !== "0.00" &&
              `; falta receber ${formatMoney(missingOf(item), item.currency, hidden)}`}
          </p>
        )}
        {item.own_share === null && item.reimbursed !== "0.00" && (
          <p className="text-muted text-sm">
            {formatMoney(item.reimbursed, item.currency, hidden)} de reembolso:{" "}
            {leftOf(item) === "0.00"
              ? "não conta nos totais"
              : `contam ${formatMoney(leftOf(item), item.currency, hidden)}`}
          </p>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-3 sm:justify-end">
        {item.transfer_id ? (
          <span className="bg-mist text-ink rounded-full px-2 py-0.5 text-xs font-medium">
            transferência
          </span>
        ) : (
          <>
            <label htmlFor={selectId} className="sr-only">
              Categoria de {item.description}
            </label>
            <select
              id={selectId}
              value={item.category_id ?? ""}
              disabled={busy}
              onChange={(e) => void choose(e.target.value)}
              className={`${SMALL} max-w-48`}
            >
              <option value="">Sem categoria</option>
              <CategoryOptions categories={categories} />
            </select>
            {item.category_source === "rule" && (
              <span className="text-muted text-xs" title="Escolhida por uma regra">
                pela regra
              </span>
            )}
          </>
        )}
        <Amount amount={item.amount} currency={item.currency} hidden={hidden} />
        {item.origin === "manual" &&
          (confirming ? (
            <span className="flex items-center gap-2 text-sm">
              <span className="text-muted">Excluir?</span>
              <button
                type="button"
                autoFocus
                disabled={busy}
                onClick={() =>
                  void run(async () => {
                    await api.deleteFinanceTransaction(item.id);
                    return null;
                  }, true)
                }
                aria-label={`Sim, excluir ${item.description}`}
                className="text-loss font-semibold hover:underline"
              >
                Sim
              </button>
              <button
                type="button"
                onClick={() => setConfirming(false)}
                aria-label={`Não excluir ${item.description}`}
                className="text-muted hover:underline"
              >
                Não
              </button>
            </span>
          ) : (
            <span className="flex items-center gap-1 text-sm">
              <button
                type="button"
                onClick={onEdit}
                aria-label={`Editar ${item.description}`}
                className={ROW_LINK}
              >
                Editar
              </button>
              <button
                type="button"
                onClick={() => setConfirming(true)}
                aria-label={`Excluir ${item.description}`}
                className={ROW_QUIET}
              >
                Excluir
              </button>
            </span>
          ))}
        {item.transfer_id && (
          <button
            type="button"
            disabled={busy}
            onClick={() =>
              void run(async () => {
                await api.unlinkTransfer(item.transfer_id ?? "");
                return "Transferência desfeita: os dois lançamentos voltam a contar.";
              }, true)
            }
            className="text-muted text-sm hover:underline"
          >
            Não é transferência
          </button>
        )}
      </div>
      {similar && (
        <p className="flex flex-wrap items-center gap-2 text-sm sm:basis-full">
          <span className="text-muted">
            Usar esta categoria nos parecidos, agora e nos próximos?
          </span>
          <button
            type="button"
            disabled={busy}
            onClick={() => void applySimilar(similar)}
            className="text-brand font-medium hover:underline"
          >
            Aplicar a parecidos
          </button>
          <button
            type="button"
            onClick={() => setSimilar(null)}
            className="text-muted hover:underline"
          >
            Só este
          </button>
        </p>
      )}
      <TransactionMarks item={item} onSaved={onMarked} />
      <TransactionReceipts item={item} />
      <p
        role="status"
        className={`text-sm empty:hidden sm:basis-full ${message?.ok === false ? "text-loss" : "text-muted"}`}
      >
        {message?.text ?? ""}
      </p>
    </li>
  );
}

function TransactionForm({
  saved,
  accounts,
  categories,
  onSaved,
}: {
  saved: api.FinanceTransaction | null;
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  onSaved: () => Promise<void>;
}) {
  const [values, setValues] = useState(() => ({
    account_id: saved?.account_id ?? accounts[0]?.id ?? "",
    posted_on: saved?.posted_on ?? todayIso(),
    direction: saved && !saved.amount.startsWith("-") ? "in" : "out",
    amount: saved ? saved.amount.replace("-", "").replace(".", ",") : "",
    description: saved?.description ?? "",
    note: saved?.note ?? "",
    category_id: saved?.category_id ?? "",
  }));
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const name = useId();
  const set = (key: keyof typeof values) => (e: { target: { value: string } }) =>
    setValues((current) => ({ ...current, [key]: e.target.value }));

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const amount = parseDecimalInput(values.amount, 2);
    if (amount === null || /^0(\.0*)?$/.test(amount)) {
      setError(`Informe o valor (${DECIMAL_HINT}).`);
      return;
    }
    if (!values.description.trim()) {
      setError("Informe uma descrição.");
      return;
    }
    const input: api.FinanceTransactionInput = {
      account_id: values.account_id,
      posted_on: values.posted_on,
      amount: values.direction === "out" ? `-${amount}` : amount,
      description: values.description.trim(),
      note: values.note.trim() || null,
      category_id: values.category_id || null,
    };
    setBusy(true);
    setError(null);
    try {
      if (saved) await api.updateFinanceTransaction(saved.id, input);
      else await api.createFinanceTransaction(input);
      await onSaved();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={(e) => void submit(e)} className="flex flex-col gap-4" noValidate>
      <fieldset className="flex flex-col gap-1.5">
        <legend className="mb-1.5 text-sm font-medium">Tipo</legend>
        <div className="bg-mist grid grid-cols-2 rounded-full p-1 text-sm font-semibold">
          {(["out", "in"] as const).map((direction) => (
            <label
              key={direction}
              className={`has-focus-visible:outline-brand cursor-pointer rounded-full px-4 py-2 text-center has-focus-visible:outline-2 ${
                values.direction === direction ? "bg-surface text-ink shadow-sm" : "text-muted"
              }`}
            >
              <input
                type="radio"
                name={name}
                value={direction}
                checked={values.direction === direction}
                onChange={set("direction")}
                className="sr-only"
              />
              {direction === "out" ? "Saída (gasto)" : "Entrada (receita)"}
            </label>
          ))}
        </div>
      </fieldset>
      <div className="grid gap-4 sm:grid-cols-2">
        <label className={LABEL}>
          Conta
          <select value={values.account_id} onChange={set("account_id")} className={FIELD}>
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        </label>
        <label className={LABEL}>
          Data
          <input
            type="date"
            value={values.posted_on}
            onChange={set("posted_on")}
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Valor
          <MoneyInput
            value={values.amount}
            onChange={set("amount")}
            placeholder="49,90"
            className={FIELD}
          />
        </label>
        <label className={LABEL}>
          Categoria
          <select value={values.category_id} onChange={set("category_id")} className={FIELD}>
            <option value="">Pelas regras (ou sem categoria)</option>
            <CategoryOptions categories={categories} />
          </select>
        </label>
        <label className={`${LABEL} sm:col-span-2`}>
          Descrição
          <input
            value={values.description}
            maxLength={200}
            onChange={set("description")}
            placeholder="Mercado do bairro"
            className={FIELD}
          />
        </label>
        <label className={`${LABEL} sm:col-span-2`}>
          Observação (opcional)
          <input value={values.note} maxLength={500} onChange={set("note")} className={FIELD} />
        </label>
      </div>
      <p role="status" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
      <button type="submit" disabled={busy} className={`${PRIMARY} self-start`}>
        {busy ? "Salvando…" : saved ? "Salvar alterações" : "Adicionar lançamento"}
      </button>
    </form>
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
