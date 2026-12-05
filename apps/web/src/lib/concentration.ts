/**
 * Concentração: o que passa do limite que a pessoa escolheu, por ativo e por classe,
 * entre as posições da carteira numa moeda. Os limites são preferência de interface
 * (ficam no navegador); sem limite, nada é apontado.
 */
import { compareDecimal } from "./analysis";
import type { AssetClass, ClassSlice, Position } from "./api";
import type { CurrencyCode } from "./format";
import { parseDecimalInput } from "./forms";

export type Limits = { asset: string | null; class: string | null };

export const NO_LIMITS: Limits = { asset: null, class: null };
export const LIMITS_KEY = "carteira:concentration";

/** "12,5" → "12.5"; fora de 1 a 100 (ou texto) → `null`. */
export function parseLimit(text: string): string | null {
  const value = parseDecimalInput(text, 2);
  if (value === null || value.startsWith("-")) return null;
  return compareDecimal(value, "1") < 0 || compareDecimal(value, "100") > 0 ? null : value;
}

function above<T extends { weight_pct: string }>(items: T[], limit: string | null): T[] {
  if (limit === null) return [];
  return items
    .filter((item) => compareDecimal(item.weight_pct, limit) > 0)
    .sort((a, b) => compareDecimal(b.weight_pct, a.weight_pct));
}

export function concentration(
  positions: Position[],
  classes: ClassSlice[],
  currency: CurrencyCode,
  limits: Limits,
) {
  const mine = <T extends { currency: CurrencyCode }>(list: T[]) =>
    list.filter((item) => item.currency === currency);
  return {
    assets: above(mine(positions), limits.asset).map((p) => ({
      key: p.ticker,
      weight: p.weight_pct,
    })),
    classes: above(mine(classes), limits.class).map((c) => ({
      key: c.asset_class as AssetClass,
      weight: c.weight_pct,
    })),
  };
}

/** Texto guardado → limites válidos; qualquer coisa estranha vira "sem limite". */
export function readLimits(stored: string | null): Limits {
  try {
    const data = JSON.parse(stored ?? "null") as Partial<Record<keyof Limits, unknown>> | null;
    const read = (value: unknown) => (typeof value === "string" ? parseLimit(value) : null);
    return { asset: read(data?.asset), class: read(data?.class) };
  } catch {
    return NO_LIMITS;
  }
}
