"use client";

import { useCallback, useId, useState } from "react";

import { LoadError } from "@/components/load-error";
import { Modal } from "@/components/modal";
import { RevealGate } from "@/components/reveal-gate";
import { ShowMore } from "@/components/show-more";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import type { FinanceCategory } from "@/lib/finance";
import { formatDate, formatDay, formatMoney } from "@/lib/format";
import { firstPage, limitFor, remaining, showMore } from "@/lib/paging";
import { count } from "@/lib/plural";
import { leftOf, missingOf, ownOf } from "@/lib/reconcile";
import { saveFile } from "@/lib/save-file";
import {
  byDay,
  type Filters,
  hasFilter,
  matches,
  NO_FILTERS,
  totals,
  transactionsCsv,
} from "@/lib/transaction-filters";

import type { TabName } from "./finance-view";
import { EntryTitle } from "./entry-title";
import { PayeeRanking } from "./payee-ranking";
import { RecurringEntries } from "./recurring-entries";
import { SavedFilters } from "./saved-filters";
import { SignedMoney } from "./resolve-panel";
import { TagTotals } from "./tag-totals";
import { CategoryOptions, TransactionForm } from "./transaction-form";
import { TransactionMarks } from "./transaction-marks";
import { TransactionReceipts } from "./transaction-receipts";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  FIELD,
  FIELD_BASE,
  ROW_ACTION,
  ROW_LINK,
} from "@/components/ui";

const SMALL =
  "border-line bg-bg focus-visible:outline-brand rounded-xl border px-2 py-1 text-sm focus-visible:outline-2";

const PICK = `${FIELD_BASE} min-w-0 max-sm:flex-1 max-sm:basis-36 sm:max-w-52`;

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
      <div className="flex flex-wrap items-center gap-2">
        <input
          type="search"
          aria-label="Buscar na descrição ou etiqueta"
          value={filters.q}
          maxLength={60}
          onChange={(e) => setFilters({ ...filters, q: e.target.value })}
          className={`${FIELD} sm:w-56`}
          placeholder="Buscar nome ou etiqueta"
        />
        <select
          aria-label="Período"
          value={filters.year ? "year" : "month"}
          onChange={(e) => setFilters({ ...filters, year: e.target.value === "year" })}
          className={PICK}
        >
          <option value="month">Só o mês</option>
          <option value="year">{month.slice(0, 4)} inteiro</option>
        </select>
        {accounts.length > 1 && (
          <select
            aria-label="Conta"
            value={filters.account}
            onChange={(e) => setFilters({ ...filters, account: e.target.value })}
            className={PICK}
          >
            <option value="">Todas as contas</option>
            {accounts.map((a) => (
              <option key={a.id} value={a.id}>
                {a.name}
              </option>
            ))}
          </select>
        )}
        <select
          aria-label="Categoria"
          value={filters.category}
          onChange={(e) => setFilters({ ...filters, category: e.target.value })}
          className={PICK}
        >
          <option value="">Todas as categorias</option>
          <option value="none">Sem categoria</option>
          <CategoryOptions categories={categories} />
        </select>
        <label className="flex min-h-11 items-center gap-2 px-1 text-sm">
          <input
            type="checkbox"
            checked={filters.pending}
            onChange={(e) => setFilters({ ...filters, pending: e.target.checked })}
            className="accent-brand size-4"
          />
          Só os não conferidos
        </label>
        <div className="flex w-full gap-2 sm:ml-auto sm:w-auto">
          <button
            type="button"
            onClick={() => onOpen("reconcile")}
            className={`${BTN_SECONDARY} max-sm:flex-1`}
          >
            Conciliar
          </button>
          <button
            type="button"
            onClick={() => setEditing("new")}
            disabled={active.length === 0}
            className={`${BTN_PRIMARY} max-sm:flex-1`}
          >
            Novo lançamento
          </button>
        </div>
      </div>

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
            onClear={() => setFilters({ ...NO_FILTERS, year: filters.year })}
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
                    · na conta, saiu {formatMoney(total.out, total.currency, hidden)} e entrou{" "}
                    {formatMoney(total.in, total.currency, hidden)}
                  </span>
                ))}
              </p>
              <button type="button" disabled={hidden} onClick={download} className={ROW_LINK}>
                Baixar CSV
              </button>
            </div>
            <p className="text-muted -mt-3 text-xs">
              É o movimento da conta: inclui caixinha, transferências e devoluções. O que é renda e
              gasto de verdade está no Resumo.
            </p>
            <PayeeRanking items={shown} categories={categories} hidden={hidden} />
            <div className="bg-surface rounded-2xl">
              {byDay(shown.slice(0, limit)).map(({ day, items }) => (
                <section key={day} aria-label={formatDate(day)}>
                  <h3 className="border-line text-muted border-b px-4 pt-4 pb-1.5 text-sm font-medium sm:px-5">
                    {formatDay(day)}
                  </h3>
                  <ul className="divide-line divide-y">
                    {items.map((item) => (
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
                </section>
              ))}
            </div>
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
  const [details, setDetails] = useState(false);
  const selectId = useId();

  async function run(action: () => Promise<string | null>, everything = false): Promise<boolean> {
    setBusy(true);
    setMessage(null);
    try {
      const text = await action();
      if (text) setMessage({ ok: true, text });
      await (everything ? onChanged() : onReload());
      return true;
    } catch (err) {
      setMessage({ ok: false, text: err instanceof Error ? err.message : "Não deu certo." });
      return false;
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

  const { name, how } = entryOf(item);
  const sub = [how, account, item.note, ...item.tags.map((tag) => `#${tag}`)].filter(Boolean);
  return (
    <li className="flex flex-col gap-2 px-4 py-3 sm:px-5">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
        <div className="min-w-0 flex-1 basis-40">
          <p className="font-medium break-words">
            {name}
            {item.reconciled && (
              <span className="text-gain ml-1.5" title="Conferido">
                ✓<span className="sr-only"> conferido</span>
              </span>
            )}
          </p>
          <p className="text-muted text-sm break-words">{sub.join(" · ")}</p>
          {item.own_share !== null && (
            <p className="text-sm">
              Sua parte: {formatMoney(ownOf(item), item.currency, hidden)}
              {missingOf(item) !== "0.00" &&
                ` · falta receber ${formatMoney(missingOf(item), item.currency, hidden)}`}
            </p>
          )}
          {item.own_share === null && item.reimbursed !== "0.00" && (
            <p className="text-sm">
              {leftOf(item) === "0.00"
                ? "Devolução: não conta nos totais"
                : `${formatMoney(item.reimbursed, item.currency, hidden)} de devolução · contam ${formatMoney(leftOf(item), item.currency, hidden)}`}
            </p>
          )}
        </div>
        <p
          className={`shrink-0 font-semibold tabular-nums sm:order-last sm:w-32 sm:text-right ${item.amount.startsWith("-") ? "" : "text-gain"}`}
        >
          <SignedMoney item={item} hidden={hidden} />
        </p>
        <div className="flex w-full items-center justify-between gap-2 sm:w-auto sm:justify-end">
          {item.transfer_id ? (
            <span className="bg-mist rounded-full px-3 py-1 text-xs font-medium">
              Transferência
            </span>
          ) : (
            <>
              <label htmlFor={selectId} className="sr-only">
                Categoria de {name}
              </label>
              <select
                id={selectId}
                value={item.category_id ?? ""}
                disabled={busy}
                title={item.category_source === "rule" ? "Escolhida por uma regra" : undefined}
                onChange={(e) => void choose(e.target.value)}
                className={`${SMALL} w-52 max-w-full min-w-0 max-sm:min-h-11`}
              >
                <option value="">Sem categoria</option>
                <CategoryOptions categories={categories} />
              </select>
            </>
          )}
          <button
            type="button"
            aria-expanded={details}
            onClick={() => setDetails(!details)}
            className={ROW_LINK}
          >
            {details ? "Fechar" : "Detalhes"}
            <span className="sr-only"> ({name})</span>
          </button>
        </div>
      </div>
      {details && (
        <div className="bg-mist flex flex-col gap-3 rounded-xl p-4 text-sm">
          <p className="break-words">
            {item.description}
            <span className="text-muted">
              {item.origin === "ofx" ? " · veio do extrato" : " · lançado à mão"}
              {item.category_source === "rule" && " · categoria escolhida por uma regra"}
            </span>
          </p>
          <EntryTitle
            item={item}
            busy={busy}
            save={(action) =>
              run(async () => {
                await action();
                return null;
              })
            }
          />
          <TransactionMarks item={item} onSaved={onMarked} />
          <TransactionReceipts item={item} />
          <div className="flex flex-wrap items-center gap-2">
            {item.origin === "manual" &&
              (confirming ? (
                <span className="flex items-center gap-2">
                  <span>Excluir este lançamento?</span>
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
                    aria-label={`Sim, excluir ${name}`}
                    className={`${ROW_ACTION} text-loss`}
                  >
                    Sim
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirming(false)}
                    aria-label={`Não excluir ${name}`}
                    className={ROW_ACTION}
                  >
                    Não
                  </button>
                </span>
              ) : (
                <>
                  <button
                    type="button"
                    onClick={onEdit}
                    aria-label={`Editar ${name}`}
                    className={ROW_ACTION}
                  >
                    Editar
                  </button>
                  <button
                    type="button"
                    onClick={() => setConfirming(true)}
                    aria-label={`Excluir ${name}`}
                    className={ROW_ACTION}
                  >
                    Excluir
                  </button>
                </>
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
                className={ROW_ACTION}
              >
                Não é transferência
              </button>
            )}
          </div>
        </div>
      )}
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
      <p
        role="status"
        className={`text-sm empty:hidden sm:basis-full ${message?.ok === false ? "text-loss" : "text-muted"}`}
      >
        {message?.text ?? ""}
      </p>
    </li>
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
