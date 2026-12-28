"use client";

import { Segmented } from "@/components/segmented";

export type EntriesView = "all" | "review" | "incomes";

/** Lançamentos de três jeitos: a lista, o que falta resolver e por renda. */
export function EntriesSwitch({
  view,
  onView,
  pending,
}: {
  view: EntriesView;
  onView: (view: EntriesView) => void;
  /** Quantos faltam resolver; sem o número onde ele não foi lido. */
  pending?: number;
}) {
  return (
    <Segmented
      label="Quais lançamentos mostrar"
      value={view}
      onChange={onView}
      options={[
        { value: "all", label: "Todos" },
        { value: "review", label: "Para resolver", count: pending },
        { value: "incomes", label: "Por renda" },
      ]}
    />
  );
}
