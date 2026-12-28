"use client";

import { useCallback, useState } from "react";

import { ColumnChart } from "@/components/charts/column-chart";
import { DonutChart, sliceColor } from "@/components/charts/donut-chart";
import { Segmented } from "@/components/segmented";
import { BTN_LINK, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { type FinanceCategory, shiftMonth } from "@/lib/finance";
import {
  formatCompactMoney,
  formatMoney,
  formatMonth,
  formatMonthLong,
  formatShare,
  toChartNumber,
} from "@/lib/format";
import {
  slicesOf,
  spendByCategory,
  spendBySubcategory,
  type SpendPart,
} from "@/lib/spending-explorer";

import type { OpenEntries } from "./finance-view";

type Period = "month" | "year";
type Loaded = {
  history: api.SpendingHistory;
  subs: Record<Period, api.SubcategorySpending[]>;
  names: ReadonlyMap<string, string>;
};

/** Para onde foi cada real: rosca e lista que abrem de categoria em subcategoria. Um extra. */
export function SpendingExplorerCard({
  month,
  categories,
  hidden,
  onEntries,
}: {
  month: string;
  categories: FinanceCategory[];
  hidden: boolean;
  onEntries: OpenEntries;
}) {
  const load = useCallback(async (): Promise<Loaded> => {
    const [history, now, year, subcategories] = await Promise.all([
      api.getSpendingHistory(month),
      api.getSubcategorySpending(month),
      api.getSubcategorySpending(month, shiftMonth(month, -11)),
      api.listSubcategories(),
    ]);
    return {
      history,
      subs: { month: now, year },
      names: new Map(subcategories.map((s) => [s.id, s.name])),
    };
  }, [month]);
  const { state } = useResource(load);
  if (state.kind === "loading")
    return (
      <div role="status" className="bg-surface h-96 animate-pulse rounded-2xl">
        <span className="sr-only">Montando o gráfico dos gastos…</span>
      </div>
    );
  if (state.kind === "error") return null;
  return (
    <SpendingExplorer
      key={month}
      month={month}
      data={state.data}
      categories={categories}
      hidden={hidden}
      onEntries={onEntries}
    />
  );
}

export function SpendingExplorer({
  month,
  data: { history, subs, names },
  categories,
  hidden,
  onEntries,
  start = null,
}: {
  month: string;
  data: Loaded;
  categories: FinanceCategory[];
  hidden: boolean;
  onEntries: OpenEntries;
  /** A categoria já aberta. */
  start?: string | null;
}) {
  const [period, setPeriod] = useState<Period>("month");
  const [open, setOpen] = useState(start);
  const [active, setActive] = useState<string | null>(null);
  const labels = new Map(categories.map((c) => [c.id, c.name]));
  const all = spendByCategory(history.rows, period, (id) =>
    id === null ? "Sem categoria" : (labels.get(id) ?? "Categoria apagada"),
  );
  if (history.rows.length === 0) return null;
  const inside = all.parts.find((part) => part.key === open);
  // Trocou para um período sem a categoria: volta a todas.
  const spend = inside ? spendBySubcategory(subs[period], inside.key, inside.total, names) : all;
  const slices = slicesOf(spend);
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const color = (part: SpendPart) =>
    sliceColor(
      slices.findIndex((slice) => slice.key === part.key),
      part.folded || part.key === "none",
    );
  const go = (key: string | null) => {
    setActive(null);
    setOpen(key);
  };
  const choose = (key: string) => {
    if (inside)
      // A busca de Lançamentos acha pela subcategoria.
      onEntries({ category: inside.key, q: names.get(key) ?? "", year: period === "year" });
    else if (key === "none") onEntries({ category: "none", way: "out", year: period === "year" });
    else go(key);
  };
  const series = inside
    ? history.rows.find((row) => (row.category_id ?? "none") === inside.key)?.values
    : undefined;
  const title = inside ? inside.label : "Todas as categorias";
  return (
    <section aria-labelledby="explorar-gastos" className={CARD}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="min-w-0 flex-1 basis-64">
          <h2 id="explorar-gastos" className={CARD_TITLE}>
            Para onde foi cada real
          </h2>
          <p className={SUBTITLE}>
            {inside
              ? "Toque numa subcategoria para ver os lançamentos."
              : "Toque numa categoria para abrir as subcategorias."}
          </p>
        </div>
        <Segmented
          label="Período do gráfico"
          value={period}
          onChange={(value) => {
            setActive(null);
            setPeriod(value);
          }}
          options={[
            { value: "month", label: "No mês" },
            { value: "year", label: "12 meses" },
          ]}
        />
      </div>
      <div className="flex min-h-9 flex-wrap items-center justify-between gap-x-4 gap-y-1 text-sm">
        <p aria-live="polite" className="font-semibold">
          {title}: {money(spend.total)}
        </p>
        {inside && (
          <button type="button" onClick={() => go(null)} className={BTN_LINK}>
            ← Todas as categorias
          </button>
        )}
      </div>
      {spend.parts.length === 0 ? (
        <p className="text-muted text-sm">
          Nenhum gasto {period === "month" ? `em ${formatMonthLong(month)}` : "nos 12 meses"}.
        </p>
      ) : (
        <div className="grid items-center gap-6 md:grid-cols-[14rem_minmax(0,1fr)]">
          {!hidden && (
            <DonutChart
              slices={slices.map((slice, index) => ({
                key: slice.key,
                label: slice.label,
                percent: slice.percent,
                text: money(slice.total),
                color: sliceColor(index, slice.folded || slice.key === "none"),
              }))}
              totalLabel={inside ? "Na categoria" : "Gastos"}
              totalText={formatCompactMoney(toChartNumber(spend.total), "BRL", hidden)}
              active={active}
              onActive={setActive}
              onChoose={(key) => key !== "rest" && choose(key)}
              ariaLabel={`${title}: ${spend.parts
                .map((p) => `${p.label} ${p.percent.toLocaleString("pt-BR")}%`)
                .join(", ")}`}
            />
          )}
          <ol className={`divide-line divide-y text-sm ${hidden ? "md:col-span-2" : ""}`}>
            {spend.parts.map((part) => {
              const key = part.folded ? "rest" : part.key;
              return (
                <li
                  key={part.key}
                  onMouseEnter={() => setActive(key)}
                  onMouseLeave={() => setActive(null)}
                >
                  <button
                    type="button"
                    onClick={() => choose(part.key)}
                    onFocus={() => setActive(key)}
                    onBlur={() => setActive(null)}
                    className={`focus-visible:outline-brand flex min-h-11 w-full items-center gap-3 rounded px-1 text-left focus-visible:outline-2 ${active === key ? "bg-mist" : ""}`}
                  >
                    {!hidden && (
                      <span
                        aria-hidden="true"
                        className="size-2.5 shrink-0 rounded-sm"
                        style={{ background: color(part) }}
                      />
                    )}
                    <span className="min-w-0 flex-1 break-words">{part.label}</span>
                    <span className="shrink-0 text-right tabular-nums">
                      {money(part.total)}
                      {!hidden && (
                        <span className="text-muted">
                          {" "}
                          · {formatShare(part.percent.toFixed(1))}
                        </span>
                      )}
                    </span>
                    <span aria-hidden="true" className="text-muted">
                      ›
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
        </div>
      )}
      {inside && series && !hidden && (
        <div className="flex flex-col gap-2">
          <h3 className="font-semibold">{inside.label}, mês a mês</h3>
          <ColumnChart
            ariaLabel={`Gasto em ${inside.label} em cada um dos 12 meses, em reais`}
            heightClass="h-40"
            hidden={hidden}
            series={[{ name: "Gasto", colorClass: "bg-series-2" }]}
            formatTick={(value) => formatCompactMoney(value, "BRL", hidden)}
            columns={history.months.map((m, index) => ({
              key: m,
              label: formatMonth(m),
              title: formatMonthLong(m),
              values: [Math.max(0, toChartNumber(series[index]))],
              texts: [money(series[index])],
            }))}
          />
        </div>
      )}
    </section>
  );
}
