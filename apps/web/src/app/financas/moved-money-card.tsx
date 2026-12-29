"use client";

import { useCallback, useState } from "react";

import { ColumnChart } from "@/components/charts/column-chart";
import { LoadError } from "@/components/load-error";
import {
  BTN_SECONDARY,
  CARD,
  CARD_TITLE,
  KPI_2,
  KPI_LABEL,
  NOTICE,
  SUBTITLE,
} from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { subtractMoney, sumMoney } from "@/lib/decimal";
import type { CategoryTotal, FinanceCategory } from "@/lib/finance";
import {
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  toChartNumber,
} from "@/lib/format";
import { whenFree } from "@/lib/when-free";

/** Categorias que são guardar dinheiro, não gastar, pelo nome. */
const STORING = /^(investimentos?|poupan[cç]a|aplica[cç](?:[aã]o|[oõ]es)|caixinhas?|cofrinhos?)\b/i;

/** As que ainda somam como gasto ou renda no mês e parecem dinheiro guardado. */
export function countedAsSpending(
  categories: FinanceCategory[],
  totals: CategoryTotal[],
): { category: FinanceCategory; total: string }[] {
  return categories
    .filter((c) => !c.neutral && STORING.test(c.name))
    .map((category) => ({
      category,
      total: sumMoney(
        totals
          .filter((t) => t.category_id === category.id && t.currency === "BRL")
          .map((t) => t.total),
      ),
    }))
    .filter((row) => row.total !== "0.00");
}

/** Uma linha por nome: a mesma categoria costuma existir como gasto e como receita. */
function byName(
  rows: api.MovedMoney["categories"],
  categories: FinanceCategory[],
  accounts: readonly { id: string; name: string }[],
) {
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const found = new Map<string, { name: string; stored: string; taken: string }>();
  for (const row of rows) {
    const name =
      row.category_id === null
        ? `Corretora: ${accounts.find((a) => a.id === row.account_id)?.name ?? "conta apagada"}`
        : (names.get(row.category_id) ?? "Categoria");
    const before = found.get(name);
    found.set(name, {
      name,
      stored: sumMoney([before?.stored ?? "0.00", row.stored]),
      taken: sumMoney([before?.taken ?? "0.00", row.taken]),
    });
  }
  return [...found.values()];
}

/**
 * Guardado e investido: o que saiu para a caixinha e os investimentos, o que voltou e a
 * diferença, mês a mês. Não é gasto nem renda, e por isso não aparece nas outras contas.
 */
export function MovedMoneyCard({
  month,
  categories,
  accounts,
  totals,
  hidden,
  onChanged,
}: {
  month: string;
  categories: FinanceCategory[];
  accounts: readonly { id: string; name: string }[];
  totals: CategoryTotal[];
  hidden: boolean;
  onChanged: () => Promise<void>;
}) {
  const load = useCallback(() => whenFree(() => api.getMovedMoney(month)), [month]);
  const { state, reload } = useResource(load);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  if (state.kind === "loading")
    return (
      <div role="status" className="bg-surface h-64 animate-pulse rounded-2xl">
        <span className="sr-only">Carregando o que você guardou…</span>
      </div>
    );
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return (
    <MovedMoney
      month={month}
      data={state.data}
      categories={categories}
      accounts={accounts}
      counted={countedAsSpending(categories, totals)}
      hidden={hidden}
      busy={busy}
      error={error}
      onLeaveOut={async (id) => {
        setBusy(true);
        setError(null);
        try {
          await api.setFinanceCategoryNeutral(id, true);
          await onChanged();
        } catch (err) {
          setError(err instanceof Error ? err.message : "Não deu certo.");
        } finally {
          setBusy(false);
        }
      }}
    />
  );
}

export function MovedMoney({
  month,
  data,
  categories,
  accounts,
  counted,
  hidden,
  busy,
  error,
  onLeaveOut,
}: {
  month: string;
  data: api.MovedMoney;
  categories: FinanceCategory[];
  accounts: readonly { id: string; name: string }[];
  counted: ReturnType<typeof countedAsSpending>;
  hidden: boolean;
  busy: boolean;
  error: string | null;
  onLeaveOut: (categoryId: string) => Promise<void>;
}) {
  const nothing = data.total_stored === "0.00" && data.total_taken === "0.00";
  if (nothing && counted.length === 0) return null;
  const brl = (value: string) => formatMoney(value, "BRL", hidden);
  const now = data.months[data.months.length - 1];
  const net = subtractMoney(now.stored, now.taken);
  const all = subtractMoney(data.total_stored, data.total_taken);
  const rows = byName(data.categories, categories, accounts);
  // Começa no primeiro mês com movimento: meses vazios antes dele não dizem nada.
  const first = data.months.findIndex((m) => m.stored !== "0.00" || m.taken !== "0.00");
  const months = first < 0 ? [] : data.months.slice(first);
  return (
    <section aria-labelledby="guardado" className={CARD}>
      <div>
        <h2 id="guardado" className={CARD_TITLE}>
          Guardado e investido
        </h2>
        <p className={SUBTITLE}>
          Caixinha, investimentos e corretora em {formatMonthLong(month)}. É dinheiro seu mudando de
          lugar: não conta como gasto nem como renda.
        </p>
      </div>
      {counted.map(({ category, total }) => (
        <div
          key={category.id}
          className={`${NOTICE} flex flex-wrap items-center justify-between gap-3`}
        >
          <p className="min-w-0 flex-1 basis-56">
            <strong className="font-semibold">“{category.name}”</strong> está contando como{" "}
            {category.kind === "expense" ? "gasto" : "renda"} ({brl(total)} no mês).{" "}
            {category.kind === "expense"
              ? "Investir é guardar, não gastar."
              : "Voltar do investimento não é renda nova."}
          </p>
          <button
            type="button"
            disabled={busy}
            onClick={() => void onLeaveOut(category.id)}
            className={`${BTN_SECONDARY} bg-surface`}
          >
            Tirar dos totais<span className="sr-only">: {category.name}</span>
          </button>
        </div>
      ))}
      <p role="alert" className="text-loss text-sm empty:hidden">
        {error ?? ""}
      </p>
      {!nothing && (
        <>
          <dl className="grid grid-cols-2 gap-4 sm:grid-cols-3">
            <Figure label="Guardou" value={brl(now.stored)} />
            <Figure label="Retirou" value={brl(now.taken)} />
            <Figure
              label={net.startsWith("-") && !hidden ? "Tirou a mais" : "Guardou a mais"}
              value={brl(net.replace("-", ""))}
            />
          </dl>
          {rows.length > 0 && (
            <ul aria-label="Por categoria no mês" className="divide-line divide-y text-sm">
              {rows.map((row) => (
                <li key={row.name} className="flex justify-between gap-4 py-2">
                  <span className="min-w-0 break-words">{row.name}</span>
                  <span className="text-right tabular-nums">
                    {[
                      row.stored !== "0.00" && `guardou ${brl(row.stored)}`,
                      row.taken !== "0.00" && `retirou ${brl(row.taken)}`,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  </span>
                </li>
              ))}
            </ul>
          )}
          {months.length > 1 && (
            <ColumnChart
              ariaLabel="Guardado e retirado por mês, em reais"
              diverging
              hidden={hidden}
              heightClass="h-48"
              series={[
                { name: "Guardou", colorClass: "bg-series-1" },
                { name: "Retirou", colorClass: "bg-series-2" },
              ]}
              extraNames={["Diferença"]}
              footer={{ total: [0, 1, 2], mean: [0, 1, 2] }}
              formatTick={(value) => formatCompactMoney(value, "BRL", hidden)}
              columns={months.map((m) => ({
                key: m.month,
                label: formatMonth(m.month),
                title: formatMonthLong(m.month),
                values: [toChartNumber(m.stored), toChartNumber(m.taken)],
                texts: [brl(m.stored), brl(m.taken)],
                extras: [brl(subtractMoney(m.stored, m.taken))],
              }))}
            />
          )}
          <p className="text-muted text-sm">
            Desde o primeiro lançamento: guardou {brl(data.total_stored)} e retirou{" "}
            {brl(data.total_taken)}
            {!hidden && all.startsWith("-")
              ? ". Saiu mais do que entrou: a diferença é rendimento ou dinheiro guardado antes do primeiro extrato."
              : `, sem contar o rendimento. Diferença: ${brl(all)}.`}
          </p>
        </>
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
