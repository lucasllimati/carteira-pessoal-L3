/**
 * De onde veio o resultado (plano 2026-12-11, 8.3): a partir do ganho de cada ativo no
 * período (`GET /portfolio/contributions`), o total, o ganho por classe e quem mais
 * puxou para cima e para baixo. Dinheiro em centavos (`decimal.ts`).
 */
import { sumMoney, toCents } from "./decimal";

const ZERO = BigInt(0);

export type ContributionRow = {
  ticker: string;
  asset_class: string;
  start: string;
  end: string;
  money_in: string;
  income: string;
  gain: string;
};

export type ContributionSummary = {
  total: string;
  byClass: { assetClass: string; gain: string }[];
  up: ContributionRow[];
  down: ContributionRow[];
  /** Quantos ficaram fora da lista de cada lado (para "e mais N"). */
  moreUp: number;
  moreDown: number;
};

const byGainDesc = (a: { gain: string }, b: { gain: string }) => {
  const diff = toCents(b.gain) - toCents(a.gain);
  return diff > ZERO ? 1 : diff < ZERO ? -1 : 0;
};

/** Com valores ocultos, as classes vêm por nome: a ordem do ganho diria quem puxou. */
export function contributionSummary(
  assets: ContributionRow[],
  assetClass: string | null,
  hidden = false,
  top = 5,
): ContributionSummary {
  const rows = assetClass === null ? assets : assets.filter((r) => r.asset_class === assetClass);
  const classes = new Map<string, string[]>();
  for (const row of rows) {
    classes.set(row.asset_class, [...(classes.get(row.asset_class) ?? []), row.gain]);
  }
  const up = rows.filter((r) => toCents(r.gain) > ZERO).sort(byGainDesc);
  const down = rows.filter((r) => toCents(r.gain) < ZERO).sort((a, b) => byGainDesc(b, a));
  return {
    total: sumMoney(rows.map((r) => r.gain)),
    byClass: [...classes.entries()]
      .map(([cls, gains]) => ({ assetClass: cls, gain: sumMoney(gains) }))
      .sort((a, b) => (hidden ? a.assetClass.localeCompare(b.assetClass) : byGainDesc(a, b))),
    up: up.slice(0, top),
    down: down.slice(0, top),
    moreUp: Math.max(0, up.length - top),
    moreDown: Math.max(0, down.length - top),
  };
}

/** Ganho em relação ao total, para a barra (0 a 100, pelo tamanho). */
export function barWidth(gain: string, rows: { gain: string }[]): number {
  const largest = rows.reduce((max, r) => {
    const cents = toCents(r.gain);
    const abs = cents < ZERO ? -cents : cents;
    return abs > max ? abs : max;
  }, ZERO);
  if (largest === ZERO) return 0;
  const cents = toCents(gain);
  const abs = cents < ZERO ? -cents : cents;
  return Number((abs * BigInt(10000)) / largest) / 100;
}
