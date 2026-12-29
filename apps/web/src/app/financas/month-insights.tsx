"use client";

import { useCallback } from "react";

import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { subSpending, type SubSpending } from "@/lib/insights-month";

type Insights = api.FinanceInsights & { parts: ReadonlyMap<string, SubSpending[]> };

/** O que sai de `/finance/insights`. São extras: se falhar, `null`, e o gráfico segue sem eles. */
export function MonthInsights({
  month,
  children,
}: {
  month: string;
  children: (insights: Insights | null) => React.ReactNode;
}) {
  const load = useCallback(async () => {
    const [insights, names] = await Promise.all([
      api.getFinanceInsights(month),
      api.listSubcategories(),
    ]);
    return { ...insights, parts: subSpending(insights.subcategories, names) };
  }, [month]);
  const { state } = useResource(load);
  if (state.kind === "loading")
    return (
      <div role="status" className="bg-surface h-64 animate-pulse rounded-2xl">
        <span className="sr-only">Comparando com os outros meses…</span>
      </div>
    );
  return children(state.kind === "ready" ? state.data : null);
}
