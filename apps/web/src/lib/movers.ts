import type { Position } from "./api";
import { toCents } from "./decimal";

type Moved = Pick<Position, "ticker" | "day_change" | "day_change_pct">;

const size = (value: bigint) => (value < BigInt(0) ? -value : value);

/**
 * Quem mais mexeu no dinheiro hoje: pela variação em reais (ou dólares) da posição, e não pelo %
 * (T15). Sem o valor em dinheiro, o ativo vai para o fim, pelo tamanho do %.
 */
export function dayMovers<T extends Moved>(positions: readonly T[], limit = 5): T[] {
  return positions
    .filter((p) => p.day_change_pct !== null)
    .sort((a, b) => {
      if (a.day_change !== null && b.day_change !== null) {
        const [x, y] = [size(toCents(a.day_change)), size(toCents(b.day_change))];
        if (x !== y) return x > y ? -1 : 1;
      } else if (a.day_change !== b.day_change) {
        return a.day_change === null ? 1 : -1;
      }
      return Math.abs(Number(b.day_change_pct)) - Math.abs(Number(a.day_change_pct));
    })
    .slice(0, limit);
}
