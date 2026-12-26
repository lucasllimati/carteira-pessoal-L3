/**
 * Lembrete de rebalancear: as classes longe da meta, pela distância que a pessoa escolheu, e a
 * data da próxima revisão (`/allocation/rebalance`). Só avisa; não diz o que comprar ou vender.
 */
import type { ClassSlice, RebalanceReminder } from "./api";
import { type ClassKey, classKey, classNameOf } from "./class-key";
import { fromCents, subtractMoney, toCents } from "./decimal";
import type { CurrencyCode } from "./format";
import { parseDecimalInput } from "./forms";

export type OffTarget = {
  assetClass: ClassKey;
  name: string;
  weight: string;
  target: string;
  /** Peso menos meta, em pontos percentuais (negativo: abaixo da meta). */
  gap: string;
};

const size = (value: string) => {
  const cents = toCents(value);
  return cents < BigInt(0) ? -cents : cents;
};

/** Classes com meta cuja distância passa de `points`, da mais longe para a mais perto. */
export function offTarget(
  classes: ClassSlice[],
  currency: CurrencyCode,
  points: string | null,
): OffTarget[] {
  if (points === null) return [];
  return classes
    .flatMap((c) =>
      c.currency === currency && c.target_pct !== null
        ? {
            assetClass: classKey(c),
            name: classNameOf(c),
            weight: c.weight_pct,
            target: c.target_pct,
            gap: subtractMoney(c.weight_pct, c.target_pct),
          }
        : [],
    )
    .filter((c) => size(c.gap) > toCents(points))
    .sort((a, b) => (size(a.gap) < size(b.gap) ? 1 : size(a.gap) > size(b.gap) ? -1 : 0));
}

/** Chegou (ou passou) o dia de revisar. */
export function reviewDue(reminder: RebalanceReminder | null, today: string): boolean {
  return reminder?.next_on != null && reminder.next_on <= today;
}

/** Os campos prontos para a API, ou o texto do erro; vazio = sem aviso. */
export function reminderInput(fields: {
  points: string;
  months: string;
}): { distance_points: string | null; every_months: number | null } | string {
  let points: string | null = null;
  if (fields.points.trim()) {
    const value = parseDecimalInput(fields.points, 2);
    if (value === null || toCents(value) < BigInt(100) || toCents(value) > BigInt(5000))
      return "Distância da meta: use um número de 1 a 50, com até 2 casas.";
    points = fromCents(toCents(value));
  }
  const months = fields.months ? Number(fields.months) : null;
  return { distance_points: points, every_months: months };
}
