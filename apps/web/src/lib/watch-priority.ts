/**
 * A nota de 1 a 5 de cada ativo acompanhado: quanto a pessoa quer comprar. Quem dá é ela; o app
 * só ordena por ela e não recomenda nada.
 */
import { compareDecimal } from "./analysis";
import type { WatchItem } from "./api";

/** Da que mais quer para a que menos quer, como aparecem na escolha. */
export const PRIORITIES: readonly { value: number; label: string }[] = [
  { value: 5, label: "5 · quero muito" },
  { value: 4, label: "4 · quero" },
  { value: 3, label: "3 · talvez" },
  { value: 2, label: "2 · só se ficar barato" },
  { value: 1, label: "1 · só de olho" },
];

export type WatchSort = "priority" | "ceiling" | "ticker";
export const WATCH_SORT: Record<WatchSort, string> = {
  priority: "Maior nota",
  ceiling: "Mais perto do teto",
  ticker: "Código",
};

type Item = Pick<WatchItem, "ticker" | "priority" | "ceiling_gap_pct">;

const byPriority = (a: Item, b: Item) => (b.priority ?? 0) - (a.priority ?? 0);
/** Do mais abaixo do teto ao mais acima; sem teto ou sem cotação, no fim. */
function byCeiling(a: Item, b: Item): number {
  const [x, y] = [a.ceiling_gap_pct, b.ceiling_gap_pct];
  if (x === null || y === null) return x === y ? 0 : x === null ? 1 : -1;
  return -compareDecimal(x, y);
}

/** Quem empata na nota se decide pelo teto, e depois pelo código. */
export function compareWatched(a: Item, b: Item, sort: WatchSort = "priority"): number {
  const code = a.ticker.localeCompare(b.ticker);
  if (sort === "ticker") return code;
  return sort === "priority"
    ? byPriority(a, b) || byCeiling(a, b) || code
    : byCeiling(a, b) || byPriority(a, b) || code;
}
