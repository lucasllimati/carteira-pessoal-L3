/** O que os gráficos do mês dizem em palavras: gasto contra o normal, natureza e remanejamento. */
import type { BudgetLine, FinanceInsights, Subcategory } from "./api";
import { fromCents, percentOf, subtractMoney, sumMoney, toCents } from "./decimal";
import type { Nature } from "./finance";

const ZERO = BigInt(0);

export type PaceReading = {
  day: string;
  spent: string;
  normal: string | null;
  /** Diferença para o normal, sem sinal. */
  gap: string;
  side: "more" | "less" | "same";
};

/** O último dia com gasto conhecido contra o normal do mesmo dia. */
export function paceReading(pace: FinanceInsights["pace"]): PaceReading | null {
  const last = pace.days.filter((d) => d.spent !== null).at(-1);
  if (!last || last.spent === null) return null;
  if (last.normal === null)
    return { day: last.day, spent: last.spent, normal: null, gap: "0.00", side: "same" };
  const gap = subtractMoney(last.spent, last.normal);
  const less = gap.startsWith("-");
  return {
    day: last.day,
    spent: last.spent,
    normal: last.normal,
    gap: less ? gap.slice(1) : gap,
    side: toCents(gap) === ZERO ? "same" : less ? "less" : "more",
  };
}

/** Sem isto a vida para; o resto é escolha. */
const NEEDED: ReadonlySet<Nature> = new Set(["essential", "fees"]);

export type NeedSplit = { needed: string; chosen: string; unknown: string; total: string };

export function needSplit(natures: FinanceInsights["natures"]): NeedSplit {
  const sum = (test: (nature: Nature | null) => boolean) =>
    sumMoney(natures.filter((n) => test(n.nature)).map((n) => n.total));
  return {
    needed: sum((n) => n !== null && NEEDED.has(n)),
    chosen: sum((n) => n !== null && !NEEDED.has(n)),
    unknown: sum((n) => n === null),
    total: sum(() => true),
  };
}

export const shareOf = (part: string, whole: string) => percentOf(part, whole, 0) ?? "0";

export type SubSpending = { id: string; name: string; total: string };

/** O gasto por subcategoria, dentro de cada categoria, do maior para o menor. */
export function subSpending(
  rows: FinanceInsights["subcategories"],
  names: Subcategory[],
): Map<string, SubSpending[]> {
  const byId = new Map(names.map((s) => [s.id, s.name]));
  const parts = new Map<string, SubSpending[]>();
  for (const row of [...rows].sort((a, b) => (toCents(a.total) < toCents(b.total) ? 1 : -1))) {
    const name = byId.get(row.subcategory_id);
    if (name === undefined) continue;
    const item = { id: row.subcategory_id, name, total: row.total };
    parts.set(row.category_id, [...(parts.get(row.category_id) ?? []), item]);
  }
  return parts;
}

export type BudgetMove = { from: string; to: string; amount: string };

/**
 * Quem estourou e de onde dá para tirar: a categoria com mais dinheiro livre primeiro. Só sugere
 * o que o servidor aceita (o orçamento de onde sai nunca chega a zero).
 */
export function budgetMoves(lines: BudgetLine[]): BudgetMove[] {
  const free = new Map(
    lines
      .filter((l) => l.budget !== null && l.remaining !== null && l.status === "ok")
      .map((l) => {
        const most = toCents(l.budget ?? "0") - BigInt(1);
        const left = toCents(l.remaining ?? "0");
        return [l.category_id, left < most ? left : most] as const;
      }),
  );
  const moves: BudgetMove[] = [];
  const over = lines
    .filter((l) => l.status === "over" && l.remaining !== null)
    .map((l) => ({ id: l.category_id, missing: -toCents(l.remaining ?? "0") }))
    .sort((a, b) => (a.missing < b.missing ? 1 : -1));
  for (const { id, missing } of over) {
    const best = [...free].sort((a, b) => (a[1] < b[1] ? 1 : -1))[0];
    if (!best || best[1] <= ZERO) break;
    const amount = best[1] < missing ? best[1] : missing;
    moves.push({ from: best[0], to: id, amount: fromCents(amount) });
    free.set(best[0], best[1] - amount);
  }
  return moves;
}
