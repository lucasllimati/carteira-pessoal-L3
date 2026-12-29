/** Cada categoria do mês contra o normal dela: a média dos meses anteriores com gasto. */
import type { SpendingHistory } from "./api";
import { fromCents, subtractMoney, toCents } from "./decimal";

const ZERO = BigInt(0);

export type NormalRow = { key: string; now: string; normal: string; gap: string };

/** O último mês da série é o escolhido. Quem mais passou do normal vem primeiro. */
export function againstNormal(history: SpendingHistory): { months: number; rows: NormalRow[] } {
  const before = history.months.slice(0, -1).map((_, i) => i);
  // Só os meses em que houve gasto: uma conta nova não parece gastar menos.
  const used = before.filter((i) => history.rows.some((row) => toCents(row.values[i]) > ZERO));
  if (used.length === 0) return { months: 0, rows: [] };
  const rows = history.rows.map((row) => {
    const now = row.values.at(-1) ?? "0.00";
    const sum = used.reduce((total, i) => total + toCents(row.values[i]), ZERO);
    const normal = fromCents(sum / BigInt(used.length));
    return { key: row.category_id ?? "none", now, normal, gap: subtractMoney(now, normal) };
  });
  return {
    months: used.length,
    rows: rows
      .filter((row) => toCents(row.now) > ZERO || toCents(row.normal) > ZERO)
      .sort((a, b) => (toCents(a.gap) < toCents(b.gap) ? 1 : -1)),
  };
}
