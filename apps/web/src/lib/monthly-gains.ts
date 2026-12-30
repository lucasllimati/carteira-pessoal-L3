/**
 * O ganho mês a mês (`GET /portfolio/monthly-gains`): o total de cada mês, o melhor e o pior,
 * quantos foram positivos, e a soma do período por tipo ou por ativo. Dinheiro em centavos
 * (`decimal.ts`).
 */
import type { MonthlyGains } from "./api";
import { type Classed, type ClassKey, classKey, classNameOf } from "./class-key";
import { fromCents, percentOf, sumMoney, toCents } from "./decimal";
import type { ContributionRow } from "./result-sources";

const ZERO = BigInt(0);

export type GainMonth = MonthlyGains["months"][number];
export type MonthTotal = { month: string; gain: string; income: string };

/** Só uma classe, quando a tela filtra por ela. */
export const monthsOf = (months: GainMonth[], only: ClassKey | null): GainMonth[] =>
  only === null
    ? months
    : months.map((m) => ({ ...m, assets: m.assets.filter((a) => classKey(a) === only) }));

export const monthTotals = (months: GainMonth[]): MonthTotal[] =>
  months.map(({ month, assets }) => ({
    month,
    gain: sumMoney(assets.map((a) => a.gain)),
    income: sumMoney(assets.map((a) => a.income)),
  }));

export function monthStats(totals: MonthTotal[]) {
  const cents = totals.map((t) => ({ ...t, cents: toCents(t.gain) }));
  if (cents.length === 0) return null;
  return {
    best: cents.reduce((top, m) => (m.cents > top.cents ? m : top)),
    worst: cents.reduce((low, m) => (m.cents < low.cents ? m : low)),
    positive: cents.filter((m) => m.cents > ZERO).length,
    negative: cents.filter((m) => m.cents < ZERO).length,
    neutral: cents.filter((m) => m.cents === ZERO).length,
  };
}

export type GainRow = {
  key: string;
  name: string;
  /** A classe, na linha de um ativo. */
  group: string | null;
  start: string;
  moneyIn: string;
  income: string;
  gain: string;
  end: string;
  /** Ganho sobre o que havia no começo mais o que entrou; `null` sem base. */
  pct: string | null;
};

/** Os meses pedidos somados numa linha por tipo ou por ativo, do maior ganho para o menor. */
export function gainRows(months: GainMonth[], by: "class" | "asset"): GainRow[] {
  const groups = new Map<string, { name: string; group: string | null }>();
  const keyOf = (row: ContributionRow) => (by === "class" ? classKey(row) : row.ticker);
  for (const { assets } of months)
    for (const row of assets)
      groups.set(keyOf(row), {
        name: by === "class" ? classNameOf(row) : row.ticker,
        group: by === "class" ? null : classNameOf(row),
      });
  return [...groups.entries()]
    .map(([key, names]) => {
      const inMonth = months.map((m) => m.assets.filter((row) => keyOf(row) === key));
      const all = inMonth.flat();
      const start = sumMoney((inMonth[0] ?? []).map((r) => r.start));
      const moneyIn = sumMoney(all.map((r) => r.money_in));
      const gain = sumMoney(all.map((r) => r.gain));
      // Só o que entrou conta na base: tirar dinheiro não muda quanto ele rendeu antes.
      const entered = all.reduce((sum, r) => {
        const cents = toCents(r.money_in);
        return cents > ZERO ? sum + cents : sum;
      }, toCents(start));
      return {
        key,
        ...names,
        start,
        moneyIn,
        income: sumMoney(all.map((r) => r.income)),
        gain,
        end: sumMoney((inMonth.at(-1) ?? []).map((r) => r.end)),
        pct: entered > ZERO ? percentOf(gain, fromCents(entered), 2) : null,
      };
    })
    .sort((a, b) => Number(toCents(b.gain) - toCents(a.gain)));
}

export type ClassMonths = { item: Classed; name: string; gains: string[] };

/** O ganho de cada tipo em cada mês, na ordem de quem mais mexeu no período. */
export function classMonths(months: GainMonth[]): ClassMonths[] {
  const items = new Map<ClassKey, Classed>();
  for (const { assets } of months) for (const row of assets) items.set(classKey(row), row);
  const size = (gains: string[]) =>
    gains.reduce((sum, gain) => {
      const cents = toCents(gain);
      return sum + (cents < ZERO ? -cents : cents);
    }, ZERO);
  return [...items.entries()]
    .map(([key, item]) => ({
      item,
      name: classNameOf(item),
      gains: months.map((m) =>
        sumMoney(m.assets.filter((a) => classKey(a) === key).map((a) => a.gain)),
      ),
    }))
    .sort((a, b) => Number(size(b.gains) - size(a.gains)));
}
