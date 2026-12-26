/** Ordem das tabelas de ativos lado a lado (FIIs e ações). */
import type { Position } from "./api";

/**
 * Pelo número da coluna, ou pelo código com `numberOf` nulo; quem não tem o número fica no fim
 * nos dois sentidos, e o empate vai pelo código.
 */
export function sortRows<T extends { position: Position }>(
  rows: readonly T[],
  numberOf: ((row: T) => number | null) | null,
  descending: boolean,
): T[] {
  const byTicker = (a: T, b: T) => a.position.ticker.localeCompare(b.position.ticker, "pt-BR");
  if (numberOf === null) {
    return [...rows].sort((a, b) => (descending ? byTicker(b, a) : byTicker(a, b)));
  }
  return [...rows].sort((a, b) => {
    const [left, right] = [numberOf(a), numberOf(b)];
    if (left === null || right === null) {
      return left === right ? byTicker(a, b) : left === null ? 1 : -1;
    }
    return (descending ? right - left : left - right) || byTicker(a, b);
  });
}
