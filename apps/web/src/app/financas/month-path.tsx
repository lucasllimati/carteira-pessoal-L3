"use client";

import { useCallback } from "react";

import { useResource } from "@/components/use-resource";
import * as api from "@/lib/api";
import type { CategoryBar, FinanceCategory } from "@/lib/finance";
import { moneyPath } from "@/lib/money-path";
import { whenFree } from "@/lib/when-free";

import type { OpenEntries } from "./finance-view";
import { MoneyPathCard } from "./money-path-card";

/** O caminho do dinheiro com a caixinha; se a leitura dela falhar, o caminho segue sem ela. */
export function MonthPath({
  month,
  income,
  expense,
  categories,
  hidden,
  onEntries,
}: {
  month: string;
  income: CategoryBar[];
  expense: CategoryBar[];
  categories: FinanceCategory[];
  hidden: boolean;
  onEntries: OpenEntries;
}) {
  const load = useCallback(() => whenFree(() => api.getMovedMoney(month)), [month]);
  const { state } = useResource(load);
  if (state.kind === "loading")
    return (
      <div role="status" className="bg-surface h-72 animate-pulse rounded-2xl">
        <span className="sr-only">Montando o caminho do dinheiro…</span>
      </div>
    );
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const moved = state.kind === "ready" ? state.data.categories : [];
  const path = moneyPath(
    income,
    expense,
    moved.map(({ category_id, stored, taken }) => ({
      key: category_id,
      label: names.get(category_id) ?? "Guardado",
      stored,
      taken,
    })),
  );
  return path && <MoneyPathCard path={path} hidden={hidden} onEntries={onEntries} />;
}
