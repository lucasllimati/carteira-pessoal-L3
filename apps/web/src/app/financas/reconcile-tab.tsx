"use client";

import { useCallback, useId, useState } from "react";

import { LoadError } from "@/components/load-error";
import { MoneyInput } from "@/components/number-input";
import {
  BTN_PRIMARY,
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  FIELD,
  KPI_2,
  KPI_LABEL,
  LABEL,
  NOTICE,
  ROW_ACTION,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { FinanceCategory } from "@/lib/finance";
import { formatDate, formatMoney, formatMonthLong } from "@/lib/format";
import { DECIMAL_HINT, parseDecimalInput } from "@/lib/forms";
import { count } from "@/lib/plural";
import { expensesFor, leftOf, type MonthMoney, monthMoney } from "@/lib/reconcile";

import { SavingsCard } from "./savings-card";

const MAX_CHOICES = 8;

type Run = (action: () => Promise<unknown>) => Promise<void>;

/**
 * Conciliar: cada entrada do mês é uma renda (e a origem dela), o reembolso de um gasto ou
 * dinheiro da própria pessoa que voltou (caixinha). Assim a renda do mês é só a renda, e o
 * gasto dividido conta só a parte de quem usa.
 */
export function ReconcileTab({
  month,
  categories,
  hidden,
  onChanged,
}: {
  month: string;
  categories: FinanceCategory[];
  hidden: boolean;
  onChanged: () => Promise<void>;
}) {
  const load = useCallback(() => api.getReconciliation(month), [month]);
  const { state, reload } = useResource(load);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (state.kind === "loading") {
    return (
      <div role="status" className="bg-surface h-64 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando a conciliação…</span>
      </div>
    );
  }
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  const data = state.data;

  const run: Run = async (action) => {
    setBusy(true);
    setError(null);
    try {
      await action();
      await onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <MonthIncome
        month={month}
        rows={monthMoney(data, categories)}
        entries={data.loose.length}
        hidden={hidden}
      />
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
      <SavingsCard month={month} hidden={hidden} busy={busy} run={run} />
      <LooseEntries
        entries={data.loose}
        expenses={data.expenses}
        categories={categories}
        hidden={hidden}
        busy={busy}
        run={run}
      />
      <LinkedReimbursements items={data.reimbursements} hidden={hidden} busy={busy} run={run} />
    </div>
  );
}

export function MonthIncome({
  month,
  rows,
  entries,
  hidden,
}: {
  month: string;
  rows: MonthMoney[];
  entries: number;
  hidden: boolean;
}) {
  return (
    <section aria-labelledby="renda-origem" className={CARD}>
      <div>
        <h2 id="renda-origem" className={CARD_TITLE}>
          De onde veio a renda de {formatMonthLong(month)}
        </h2>
        <p className={SUBTITLE}>
          Só o que é renda de verdade. Reembolsos ligados e dinheiro da caixinha ficam de fora.
        </p>
      </div>
      {rows.length === 0 && (
        <p className="text-muted text-sm">
          Nenhum lançamento neste mês. Importe o extrato ou lance a renda em Lançamentos.
        </p>
      )}
      {rows.map((row) => {
        const money = (value: string) => formatMoney(value, row.currency, hidden);
        return (
          <div key={row.currency} className="flex flex-col gap-4">
            <dl className="grid grid-cols-2 gap-4 lg:grid-cols-4">
              <Figure label="Renda com origem" value={money(row.income)} />
              <Figure label="Entradas sem origem" value={money(row.loose)} />
              <Figure label="Seus gastos" value={money(row.spent)} />
              <Figure label="Renda menos gastos" value={money(row.left)} />
            </dl>
            {row.sources.length > 0 && (
              <ul className="divide-line divide-y text-sm">
                {row.sources.map((source) => (
                  <li key={source.key} className="flex justify-between gap-4 py-2">
                    <span className="min-w-0 break-words">{source.label}</span>
                    <span className="font-semibold tabular-nums">{money(source.total)}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        );
      })}
      {entries > 0 && (
        <p className={NOTICE}>
          {count(entries, "entrada", "entradas")} sem origem ainda{" "}
          {entries === 1 ? "soma" : "somam"} como renda nas outras telas. Diga abaixo o que é.
        </p>
      )}
    </section>
  );
}

function Figure({ label, value }: { label: string; value: string }) {
  return (
    <div className="min-w-0">
      <dt className={KPI_LABEL}>{label}</dt>
      <dd className={`${KPI_2} max-sm:text-lg`}>{value}</dd>
    </div>
  );
}

export function LooseEntries({
  entries,
  expenses,
  categories,
  hidden,
  busy,
  run,
}: {
  entries: api.FinanceTransaction[];
  expenses: api.FinanceTransaction[];
  categories: FinanceCategory[];
  hidden: boolean;
  busy: boolean;
  run: Run;
}) {
  const [linking, setLinking] = useState<string | null>(null);
  const sources = categories.filter((c) => c.kind === "income" && !c.neutral);
  return (
    <section aria-labelledby="entradas-soltas" className={CARD}>
      <div>
        <h2 id="entradas-soltas" className={CARD_TITLE}>
          Entradas para conferir
        </h2>
        <p className={SUBTITLE}>
          Diga o que é cada uma: renda, reembolso de um gasto que você pagou ou dinheiro seu que
          voltou.
        </p>
      </div>
      {entries.length === 0 ? (
        <p className="text-muted text-sm">Tudo conferido: nenhuma entrada solta neste mês.</p>
      ) : (
        <ul className="divide-line divide-y">
          {entries.map((item) => (
            <li key={item.id} className="flex flex-col gap-3 py-4 first:pt-0 last:pb-0">
              <div className="flex items-start justify-between gap-4">
                <div className="min-w-0">
                  <p className="font-medium break-words">{item.description}</p>
                  <p className="text-muted text-sm">
                    {formatDate(item.posted_on)}
                    {item.reimbursed !== "0.00" &&
                      ` · ${formatMoney(item.reimbursed, item.currency, hidden)} já ligados a um gasto`}
                  </p>
                </div>
                <p className="font-semibold tabular-nums">
                  {formatMoney(leftOf(item), item.currency, hidden)}
                </p>
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label={`Origem da renda: ${item.description}`}
                  value=""
                  disabled={busy}
                  onChange={(e) =>
                    void run(() =>
                      api.categorizeFinanceTransaction(item.id, { category_id: e.target.value }),
                    )
                  }
                  className={`${FIELD} sm:w-56`}
                >
                  <option value="" disabled>
                    É renda: escolha a origem
                  </option>
                  {sources.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name}
                    </option>
                  ))}
                </select>
                <button
                  type="button"
                  disabled={busy}
                  aria-expanded={linking === item.id}
                  onClick={() => setLinking(linking === item.id ? null : item.id)}
                  className={BTN_SECONDARY}
                >
                  É reembolso<span className="sr-only"> ({item.description})</span>
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => void run(() => api.markOwnMoney(item.id))}
                  className={BTN_SECONDARY}
                >
                  É dinheiro meu que voltou<span className="sr-only"> ({item.description})</span>
                </button>
              </div>
              {linking === item.id && (
                <PickExpense
                  income={item}
                  expenses={expenses}
                  hidden={hidden}
                  busy={busy}
                  onLink={(expense, amount) =>
                    void run(() => api.linkReimbursement(expense, item.id, amount))
                  }
                />
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function PickExpense({
  income,
  expenses,
  hidden,
  busy,
  onLink,
}: {
  income: api.FinanceTransaction;
  expenses: api.FinanceTransaction[];
  hidden: boolean;
  busy: boolean;
  onLink: (expenseId: string, amount: string | null) => void;
}) {
  const key = useId();
  const [search, setSearch] = useState("");
  const [chosen, setChosen] = useState<string | null>(null);
  const [amount, setAmount] = useState("");
  const found = expensesFor(income, expenses, search);
  const shown = found.slice(0, MAX_CHOICES);
  const typed = amount.trim() === "" ? null : parseDecimalInput(amount, 2);
  const invalid = amount.trim() !== "" && typed === null;
  // Mudou a busca e o escolhido saiu da lista: não liga um gasto que não se vê.
  const picked = shown.some((item) => item.id === chosen) ? chosen : null;
  return (
    <form
      className="bg-mist flex flex-col gap-3 rounded-xl p-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (picked && !invalid) onLink(picked, typed);
      }}
    >
      <div>
        <label htmlFor={`${key}-busca`} className={LABEL}>
          Qual gasto essa entrada devolve?
        </label>
        <input
          id={`${key}-busca`}
          type="search"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Busque pelo nome ou valor"
          className={FIELD}
        />
      </div>
      {shown.length === 0 ? (
        <p className="text-muted text-sm">
          Nenhum gasto encontrado neste mês nem nos 90 dias antes dele.
        </p>
      ) : (
        <fieldset className="flex flex-col">
          <legend className="sr-only">Gastos</legend>
          {shown.map((item) => (
            <label key={item.id} className="flex min-h-11 items-center gap-3 text-sm">
              <input
                type="radio"
                name={`${key}-gasto`}
                checked={picked === item.id}
                onChange={() => setChosen(item.id)}
                className="accent-brand size-4 shrink-0"
              />
              <span className="min-w-0 flex-1 break-words">
                {item.description}
                <span className="text-muted"> · {formatDate(item.posted_on)}</span>
              </span>
              <span className="tabular-nums">
                {formatMoney(leftOf(item), item.currency, hidden)}
              </span>
            </label>
          ))}
          {found.length > shown.length && (
            <p className="text-muted text-xs">
              Os {MAX_CHOICES} mais perto da data. Busque para achar os outros.
            </p>
          )}
        </fieldset>
      )}
      <div className="flex flex-wrap items-end gap-3">
        <div className="w-full sm:w-52">
          <label htmlFor={`${key}-valor`} className={LABEL}>
            Quanto foi reembolso (opcional)
          </label>
          <MoneyInput
            id={`${key}-valor`}
            value={amount}
            onChange={(e) => setAmount(e.target.value)}
            placeholder="Tudo"
            aria-invalid={invalid}
            className={FIELD}
          />
        </div>
        <button type="submit" disabled={busy || !picked || invalid} className={BTN_PRIMARY}>
          Ligar ao gasto
        </button>
      </div>
      {invalid && <p className="text-loss text-sm">Valor inválido: {DECIMAL_HINT}.</p>}
    </form>
  );
}

export function LinkedReimbursements({
  items,
  hidden,
  busy,
  run,
}: {
  items: api.Reimbursement[];
  hidden: boolean;
  busy: boolean;
  run: Run;
}) {
  if (items.length === 0) return null;
  return (
    <section aria-labelledby="reembolsos-ligados" className={CARD}>
      <div>
        <h2 id="reembolsos-ligados" className={CARD_TITLE}>
          Reembolsos ligados
        </h2>
        <p className={SUBTITLE}>
          O gasto conta só a sua parte, no mês da compra. O saldo da conta não muda.
        </p>
      </div>
      <ul className="divide-line divide-y text-sm">
        {items.map(({ id, expense, income, amount }) => (
          <li key={id} className="flex flex-wrap items-center justify-between gap-3 py-3">
            <div className="min-w-0 flex-1 basis-64">
              <p className="font-medium break-words">
                {formatMoney(amount, income.currency, hidden)} de {income.description} →{" "}
                {expense.description}
              </p>
              <p className="text-muted">
                Pagou {formatMoney(expense.amount.replace("-", ""), expense.currency, hidden)} em{" "}
                {formatDate(expense.posted_on)}; sua parte agora é{" "}
                {formatMoney(leftOf(expense), expense.currency, hidden)}
              </p>
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={() => void run(() => api.unlinkReimbursement(id))}
              className={ROW_ACTION}
            >
              Desfazer<span className="sr-only"> o reembolso {income.description}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
