"use client";

import { useCallback } from "react";

import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import { subSpending, type SubSpending } from "@/lib/insights-month";

import type { TabName } from "./finance-view";
import { NatureCard } from "./nature-card";
import { PaceCard } from "./pace-card";

const NO_PARTS: ReadonlyMap<string, SubSpending[]> = new Map();

/** Os cartões que saem de `/finance/insights`. São extras: se falhar, o Resumo segue sem eles. */
export function MonthInsights({
  month,
  hidden,
  onOpen,
  path,
  children,
}: {
  month: string;
  hidden: boolean;
  onOpen: (tab: TabName) => void;
  /** O caminho do dinheiro, logo depois do ritmo. */
  path: React.ReactNode;
  /** Os gastos por categoria, ao lado de para que servem. */
  children: (parts: ReadonlyMap<string, SubSpending[]>) => React.ReactNode;
}) {
  const load = useCallback(async () => {
    const [insights, names] = await Promise.all([
      api.getFinanceInsights(month),
      api.listSubcategories(),
    ]);
    return { ...insights, parts: subSpending(insights.subcategories, names) };
  }, [month]);
  const { state } = useResource(load);
  return (
    <>
      {state.kind === "loading" && (
        <div role="status" className="bg-surface h-64 animate-pulse rounded-2xl">
          <span className="sr-only">Comparando com os outros meses…</span>
        </div>
      )}
      {state.kind === "ready" && <PaceCard pace={state.data.pace} hidden={hidden} />}
      {path}
      <div className="grid grid-cols-1 items-start gap-6 lg:grid-cols-2 lg:[&>*:only-child]:col-span-2">
        {children(state.kind === "ready" ? state.data.parts : NO_PARTS)}
        {state.kind === "ready" && (
          <NatureCard
            natures={state.data.natures}
            hidden={hidden}
            onSetUp={() => onOpen("accounts")}
          />
        )}
      </div>
    </>
  );
}
