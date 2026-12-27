"use client";

import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import {
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  KPI_2,
  KPI_LABEL,
  NOTICE,
  ROW_ACTION,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { sumMoney } from "@/lib/decimal";
import { entryOf } from "@/lib/entry-name";
import type { FinanceCategory } from "@/lib/finance";
import { formatDate, formatMoney, formatMonthLong } from "@/lib/format";
import { count } from "@/lib/plural";
import { looseIncome, type MonthMoney, monthMoney, ownOf } from "@/lib/reconcile";
import { whenFree } from "@/lib/when-free";

import { BoxUsesCard } from "./box-uses-card";
import type { TabName } from "./finance-view";
import { AllTransactions } from "./reconcile-list";
import type { Run } from "./resolve-panel";
import { SavingsCard } from "./savings-card";

/**
 * Conciliar: todas as transações do mês, de qualquer conta ou cartão, e o que cada uma é:
 * renda (com a origem), gasto (com a categoria), reembolso, transferência ou dinheiro da
 * própria pessoa que mudou de lugar (caixinha). Assim a renda do mês é só a renda, e o gasto
 * dividido conta só a parte de quem usa.
 */
export function ReconcileTab({
  month,
  accounts,
  categories,
  hidden,
  onChanged,
  onMonth,
  onOpen,
}: {
  month: string;
  accounts: api.FinanceAccount[];
  categories: FinanceCategory[];
  hidden: boolean;
  onChanged: () => Promise<void>;
  onMonth: (month: string) => void;
  onOpen: (tab: TabName) => void;
}) {
  const load = useCallback(() => api.getReconciliation(month), [month]);
  const { state, reload } = useResource(load);
  const loadBox = useCallback(() => whenFree(() => api.getBoxUses(month)), [month]);
  // Um extra: se falhar, a conciliação segue sem ele.
  const box = useResource(loadBox);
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
  const cards = new Set(accounts.filter((a) => a.kind === "credit_card").map((a) => a.id));
  const loose = looseIncome(data, cards);

  const run: Run = async (action) => {
    setBusy(true);
    setError(null);
    try {
      await action();
      // Relê aqui e avisa as outras abas; a lista fica onde está, com os filtros.
      await Promise.all([reload(), box.reload(), onChanged()]);
      return true;
    } catch (err) {
      setError(err instanceof Error ? err.message : "Não deu certo.");
      return false;
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <MonthIncome month={month} rows={monthMoney(data, loose, categories)} hidden={hidden} />
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
      <SavingsCard month={month} hidden={hidden} busy={busy} run={run} />
      {box.state.kind === "ready" && (
        <BoxUsesCard data={box.state.data} hidden={hidden} busy={busy} run={run} />
      )}
      <AllTransactions
        data={data}
        fromBox={
          new Set(
            box.state.kind === "ready"
              ? box.state.data.items
                  .filter((item) => !item.suggested)
                  .flatMap((item) => item.expenses.map((e) => e.id))
              : [],
          )
        }
        accounts={accounts}
        categories={categories}
        hidden={hidden}
        busy={busy}
        error={error}
        run={run}
        onMonth={onMonth}
      />
      <Receivables items={data.receivable} hidden={hidden} onOpen={() => onOpen("receivables")} />
      <LinkedReimbursements items={data.reimbursements} hidden={hidden} busy={busy} run={run} />
    </div>
  );
}

export function MonthIncome({
  month,
  rows,
  hidden,
}: {
  month: string;
  rows: MonthMoney[];
  hidden: boolean;
}) {
  return (
    <section aria-labelledby="renda-origem" className={CARD}>
      <div>
        <h2 id="renda-origem" className={CARD_TITLE}>
          Renda e gastos de {formatMonthLong(month)}
        </h2>
        <p className={SUBTITLE}>
          Sem contar devoluções, transferências nem o dinheiro da caixinha.
        </p>
      </div>
      {rows.length === 0 && (
        <p className="text-muted text-sm">Nenhuma renda nem gasto neste mês.</p>
      )}
      {rows.map((row) => {
        const money = (value: string) => formatMoney(value, row.currency, hidden);
        return (
          <div key={row.currency} className="flex flex-col gap-3">
            <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
              <Figure label="Renda" value={money(row.income)} />
              <Figure label="Seus gastos" value={money(row.spent)} />
              <Figure label="Sobra" value={money(row.left)} />
            </dl>
            {row.sources.length > 0 && (
              <details className="text-sm">
                <summary className="text-brand focus-visible:outline-brand flex min-h-11 w-fit cursor-pointer items-center font-medium focus-visible:outline-2">
                  De onde veio a renda
                </summary>
                <ul className="divide-line divide-y">
                  {row.sources.map((source) => (
                    <li key={source.key} className="flex justify-between gap-4 py-2">
                      <span className="min-w-0 break-words">{source.label}</span>
                      <span className="font-semibold tabular-nums">{money(source.total)}</span>
                    </li>
                  ))}
                </ul>
              </details>
            )}
            {row.loose !== "0.00" && (
              <p className={NOTICE}>
                Entraram mais <strong className="font-semibold">{money(row.loose)}</strong> que você
                ainda não disse o que são. Até lá, as outras telas contam como renda.
              </p>
            )}
          </div>
        );
      })}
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

/** Uma linha: quanto falta voltar dos gastos divididos. Quem deve fica na aba A receber. */
export function Receivables({
  items,
  hidden,
  onOpen,
}: {
  items: api.Reconciliation["receivable"];
  hidden: boolean;
  onOpen: () => void;
}) {
  if (items.length === 0) return null;
  const currencies = [...new Set(items.map((item) => item.expense.currency))];
  return (
    <section
      aria-label="Falta receber"
      className="bg-surface flex flex-wrap items-center justify-between gap-3 rounded-2xl p-5 text-sm sm:px-6"
    >
      <p className="min-w-0 flex-1 basis-56">
        Falta receber{" "}
        <strong className="font-semibold tabular-nums">
          {currencies
            .map((currency) =>
              formatMoney(
                sumMoney(
                  items.filter((i) => i.expense.currency === currency).map((i) => i.missing),
                ),
                currency,
                hidden,
              ),
            )
            .join(" + ")}
        </strong>{" "}
        de {count(items.length, "gasto dividido", "gastos divididos")}.
      </p>
      <button type="button" onClick={onOpen} className={BTN_SECONDARY}>
        Ver quem deve
      </button>
    </section>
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
          Devoluções já ligadas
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
                {formatMoney(amount, income.currency, hidden)} de {entryOf(income).name} →{" "}
                {entryOf(expense).name}
              </p>
              <p className="text-muted">
                Pagou {formatMoney(expense.amount.replace("-", ""), expense.currency, hidden)} em{" "}
                {formatDate(expense.posted_on)}; sua parte agora é{" "}
                {formatMoney(ownOf(expense), expense.currency, hidden)}
              </p>
            </div>
            <button
              type="button"
              disabled={busy}
              onClick={() => void run(() => api.unlinkReimbursement(id))}
              className={ROW_ACTION}
            >
              Desfazer
              <span className="sr-only"> o reembolso {entryOf(income).name}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
