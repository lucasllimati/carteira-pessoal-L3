"use client";

import { useCallback } from "react";

import { CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { type FinanceMonthFlow, shiftMonth } from "@/lib/finance";
import { formatMoney, formatMonthLong, formatPercent, formatShare } from "@/lib/format";
import { yearAgo, type YearAgoRow } from "@/lib/year-ago";

const LABELS: Record<YearAgoRow["key"], { name: string; note: string }> = {
  net_worth: { name: "Patrimônio em reais", note: "Ações e fundos pelo preço médio." },
  income: { name: "Proventos por mês", note: "Média de 12 meses fechados, em reais." },
  savings: {
    name: "Taxa de poupança",
    note: "Quanto sobrou do que entrou, em 12 meses fechados.",
  },
};

/** Você há um ano: some enquanto não há um ano de dados. */
export function YearAgoCard({
  month,
  history,
  income,
  closed,
  hidden,
}: {
  /** AAAA-MM de hoje. */
  month: string;
  history: api.NetWorthPoint[];
  income: api.IncomeOverview["months"];
  closed: FinanceMonthFlow[];
  hidden: boolean;
}) {
  const past = shiftMonth(month, -12);
  const load = useCallback(() => api.getFinanceSummary(past), [past]);
  const { state } = useResource(load);
  if (state.kind === "loading") return null;
  const closedBefore = state.kind === "ready" ? state.data.closed : [];
  const rows = yearAgo({ month, history, income, closed, closedBefore });
  return rows.length === 0 ? null : <YearAgo rows={rows} past={past} hidden={hidden} />;
}

export function YearAgo({
  rows,
  past,
  hidden,
}: {
  rows: YearAgoRow[];
  past: string;
  hidden: boolean;
}) {
  const show = (row: YearAgoRow, value: string) =>
    row.kind === "money" ? formatMoney(value, "BRL", hidden) : formatShare(value, hidden);
  return (
    <section aria-labelledby="ha-um-ano" className={CARD}>
      <div>
        <h2 id="ha-um-ano" className={CARD_TITLE}>
          Você há um ano
        </h2>
        <p className={SUBTITLE}>
          Hoje ao lado de {formatMonthLong(past)}. Compara o tamanho: o dinheiro que você guardou no
          caminho também conta.
        </p>
      </div>
      <dl className="grid gap-3 sm:grid-cols-[repeat(auto-fit,minmax(14rem,1fr))]">
        {rows.map((row) => (
          <div key={row.key} className="bg-mist flex flex-col gap-1 rounded-xl p-4">
            <dt className="text-sm font-medium">{LABELS[row.key].name}</dt>
            <dd className="font-display text-xl font-semibold tabular-nums">
              {show(row, row.now)}
            </dd>
            <dd className="text-muted text-sm tabular-nums">Há um ano: {show(row, row.then)}</dd>
            {!hidden && <Change row={row} />}
            <dd className="text-muted text-xs">{LABELS[row.key].note}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function Change({ row }: { row: YearAgoRow }) {
  const value = Number(row.change);
  if (value === 0) return <dd className="text-sm">Igual ao de um ano atrás</dd>;
  const down = value < 0;
  const size = row.change.replace("-", "");
  const amount =
    row.kind === "money"
      ? formatMoney(size, "BRL")
      : `${size.replace(".", ",")} ${size === "1.0" ? "ponto" : "pontos"}`;
  return (
    <dd className={`text-sm font-medium tabular-nums ${down ? "text-loss" : "text-gain"}`}>
      {down ? "▼" : "▲"} {amount} {down ? "a menos" : "a mais"}
      {row.changePct !== null && ` (${formatPercent(row.changePct)})`}
    </dd>
  );
}
