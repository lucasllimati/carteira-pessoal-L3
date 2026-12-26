/**
 * De onde veio o resultado (plano 2026-12-11, 8.3): a partir do ganho de cada ativo no
 * período (`GET /portfolio/contributions`), o total, o ganho por classe e quem mais
 * puxou para cima e para baixo. Dinheiro em centavos (`decimal.ts`).
 */
import type { Contributions } from "./api";
import { type ClassKey, classKey, classNameOf } from "./class-key";
import { sumMoney, toCents } from "./decimal";

const ZERO = BigInt(0);

export type ContributionRow = Contributions["assets"][number];

export type ContributionSummary = {
  total: string;
  byClass: { assetClass: ClassKey; name: string; gain: string }[];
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
  assetClass: ClassKey | null,
  hidden = false,
  top = 5,
): ContributionSummary {
  const rows = assetClass === null ? assets : assets.filter((r) => classKey(r) === assetClass);
  const classes = new Map<ClassKey, { name: string; gains: string[] }>();
  for (const row of rows) {
    const found = classes.get(classKey(row));
    if (found) found.gains.push(row.gain);
    else classes.set(classKey(row), { name: classNameOf(row), gains: [row.gain] });
  }
  const up = rows.filter((r) => toCents(r.gain) > ZERO).sort(byGainDesc);
  const down = rows.filter((r) => toCents(r.gain) < ZERO).sort((a, b) => byGainDesc(b, a));
  return {
    total: sumMoney(rows.map((r) => r.gain)),
    byClass: [...classes.entries()]
      .map(([assetClass, { name, gains }]) => ({ assetClass, name, gain: sumMoney(gains) }))
      .sort((a, b) => (hidden ? a.name.localeCompare(b.name, "pt-BR") : byGainDesc(a, b))),
    up: up.slice(0, top),
    down: down.slice(0, top),
    moreUp: Math.max(0, up.length - top),
    moreDown: Math.max(0, down.length - top),
  };
}

/**
 * O ganho além do CDI e do IPCA, somado. `partial`: algum ativo ficou de fora (os em dólar);
 * `null` se nenhum tem a comparação.
 */
export function gainAbove(
  assets: ContributionRow[],
  assetClass: ClassKey | null,
): { cdi: string | null; ipca: string | null; partial: boolean } | null {
  const rows = assetClass === null ? assets : assets.filter((r) => classKey(r) === assetClass);
  const known = (pick: (row: ContributionRow) => string | null | undefined) =>
    rows.map(pick).filter((value): value is string => value != null);
  const cdi = known((r) => r.above_cdi);
  const ipca = known((r) => r.above_ipca);
  if (cdi.length === 0 && ipca.length === 0) return null;
  return {
    cdi: cdi.length === 0 ? null : sumMoney(cdi),
    ipca: ipca.length === 0 ? null : sumMoney(ipca),
    partial: Math.max(cdi.length, ipca.length) < rows.length,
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
