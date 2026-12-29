"use client";

import { useCallback, useState } from "react";

import { LoadError } from "@/components/load-error";
import { BTN_LINK, CARD, CARD_TITLE, SUBTITLE } from "@/components/ui";
import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { toCents } from "@/lib/decimal";
import { currentMonth, type FinanceCategory } from "@/lib/finance";
import { formatMoney, isNegative, toChartNumber } from "@/lib/format";
import { againstNormal } from "@/lib/month-normal";
import { count } from "@/lib/plural";

import type { OpenEntries } from "./finance-view";

const SHORT = 8;
type Props = {
  month: string;
  categories: FinanceCategory[];
  hidden: boolean;
  onEntries: OpenEntries;
};

/** Cada categoria contra o normal dela. */
export function NormalCard(props: Props) {
  const { month } = props;
  const load = useCallback(() => api.getSpendingHistory(month), [month]);
  const { state, reload } = useResource(load);
  if (state.kind === "loading")
    return (
      <div role="status" className="bg-surface h-72 animate-pulse rounded-2xl">
        <span className="sr-only">Comparando as categorias…</span>
      </div>
    );
  if (state.kind === "error") return <LoadError message={state.message} onRetry={reload} />;
  return <NormalView {...props} history={state.data} />;
}

/** Barra = este mês; risco = o normal. Os dois valores estão escritos (skill dataviz). */
export function NormalView({
  month,
  categories,
  hidden,
  onEntries,
  history,
}: Props & { history: api.SpendingHistory }) {
  const [all, setAll] = useState(false);
  const { months, rows } = againstNormal(history);
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const top = Math.max(1, ...rows.flatMap((r) => [toChartNumber(r.now), toChartNumber(r.normal)]));
  return (
    <section aria-labelledby="contra-normal" className={CARD}>
      <div>
        <h2 id="contra-normal" className={CARD_TITLE}>
          Cada categoria contra o seu normal
        </h2>
        <p className={SUBTITLE}>
          {months === 0
            ? "Aparece quando houver gastos em um mês anterior."
            : `A barra é este mês; o risco é a sua média de ${count(months, "mês", "meses")}. Quem mais passou vem primeiro.${month === currentMonth() ? " O mês ainda não acabou." : ""}`}
        </p>
      </div>
      {rows.length > 0 && (
        <ul className="flex flex-col gap-1">
          {(all ? rows : rows.slice(0, SHORT)).map((row) => {
            const label =
              row.key === "none" ? "Sem categoria" : (names.get(row.key) ?? "Categoria apagada");
            const less = isNegative(row.gap);
            const same = toCents(row.gap) === BigInt(0);
            const known = toCents(row.normal) !== BigInt(0);
            return (
              <li key={row.key}>
                <button
                  type="button"
                  onClick={() =>
                    onEntries({ category: row.key, way: row.key === "none" ? "out" : undefined })
                  }
                  className="focus-visible:outline-brand hover:bg-mist flex w-full flex-col gap-1.5 rounded-lg px-1 py-2 text-left text-sm focus-visible:outline-2"
                >
                  <span className="flex w-full flex-wrap justify-between gap-x-3">
                    <span className="font-medium">{label}</span>
                    <span className="tabular-nums">
                      {money(row.now)}
                      <span className="text-muted">
                        {" "}
                        · {known ? `normal ${money(row.normal)}` : "sem gasto antes"}
                        {!hidden &&
                          known &&
                          (same
                            ? " · igual"
                            : ` · ${money(less ? row.gap.slice(1) : row.gap)} a ${less ? "menos" : "mais"}`)}
                      </span>
                    </span>
                  </span>
                  {!hidden && (
                    <span
                      aria-hidden="true"
                      className="bg-mist relative block h-2.5 w-full rounded-full"
                    >
                      <span
                        className="bg-series-2 absolute inset-y-0 left-0 rounded-full"
                        style={{ width: `${(toChartNumber(row.now) / top) * 100}%` }}
                      />
                      {known && (
                        <span
                          className="bg-ink ring-surface absolute -inset-y-1 w-0.5 ring-2"
                          style={{
                            left: `min(${(toChartNumber(row.normal) / top) * 100}%, 100% - 2px)`,
                          }}
                        />
                      )}
                    </span>
                  )}
                </button>
              </li>
            );
          })}
        </ul>
      )}
      {rows.length > SHORT && (
        <button
          type="button"
          aria-expanded={all}
          onClick={() => setAll(!all)}
          className={`${BTN_LINK} self-start`}
        >
          {all ? "Ver só as que mais passaram" : `Ver todas (${rows.length})`}
        </button>
      )}
    </section>
  );
}
