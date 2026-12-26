/**
 * Concentração: o que passa do limite que a pessoa escolheu, por ativo e por classe,
 * entre as posições da carteira numa moeda. Os limites ficam na conta da pessoa
 * (`/allocation/limits`); sem limite, nada é apontado.
 */
import { compareDecimal } from "./analysis";
import type { ClassSlice, Position } from "./api";
import { classKey, classNameOf } from "./class-key";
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
      key: classKey(c),
      name: classNameOf(c),
      weight: c.weight_pct,
    })),
  };
}
