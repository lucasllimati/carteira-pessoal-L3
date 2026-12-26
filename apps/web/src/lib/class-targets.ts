/** Metas por classe do formulário: as fixas e as criadas pela pessoa vão separadas à API. */
import type { AssetClass, ClassSlice, CustomClass } from "./api";
import { type ClassKey, classKey, classOptions } from "./class-key";
import { targetsPayload } from "./classes";
import type { CurrencyCode } from "./format";

/** "40.00" → "40"; "12.50" → "12,50" (formato do campo). */
const field = (value: string) => value.replace(/\.00$/, "").replace(".", ",");

/** O valor salvo de cada classe da moeda, pela chave; vazio = sem meta. */
export function savedTargets(
  currency: CurrencyCode,
  slices: readonly ClassSlice[],
  custom: readonly CustomClass[],
): Record<ClassKey, string> {
  return Object.fromEntries(
    classOptions(currency, custom).map((of) => {
      const key = classKey(of);
      const target = slices.find((s) => s.currency === currency && classKey(s) === key)?.target_pct;
      return [key, target ? field(target) : ""];
    }),
  );
}

/** Os campos no formato da API: `targets` das classes fixas, `custom` das criadas (pelo id). */
export function splitTargets(
  values: Record<ClassKey, string>,
  custom: readonly CustomClass[],
): { targets: Partial<Record<AssetClass, string>>; custom: Record<string, string> } {
  const ids = new Set(custom.map((c) => c.id));
  const entries = Object.entries(targetsPayload(values)) as [ClassKey, string][];
  return {
    targets: Object.fromEntries(entries.filter(([key]) => !ids.has(key))),
    custom: Object.fromEntries(entries.filter(([key]) => ids.has(key))),
  };
}
