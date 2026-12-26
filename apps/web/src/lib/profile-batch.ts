import type { AssetProfile } from "./api";
import { fieldApplies } from "./distribution";

export type BatchField = "category" | "sector" | "segment" | "manager" | "administrator" | "region";

export const BATCH_FIELDS: readonly { value: BatchField; label: string }[] = [
  { value: "category", label: "Categoria" },
  { value: "sector", label: "Setor" },
  { value: "segment", label: "Segmento" },
  { value: "manager", label: "Gestora" },
  { value: "administrator", label: "Administrador" },
  { value: "region", label: "Região" },
];

/** Dos ativos marcados, os que aceitam o campo (gestora e administrador só valem em fundos). */
export function batchTargets(
  items: readonly AssetProfile[],
  selected: ReadonlySet<string>,
  field: BatchField,
): AssetProfile[] {
  return items.filter(
    (item) =>
      selected.has(item.ticker) &&
      ((field !== "manager" && field !== "administrator") || fieldApplies(item.asset_class, field)),
  );
}
