/**
 * Quanto a parte da bolsa cresceu em cada período, separando o que é dinheiro novo do que é
 * valorização: um aporte aumenta o patrimônio, mas não é ganho. Usa a série da Evolução; o
 * dinheiro fica em centavos (`decimal.ts`) e `number` só entra na taxa composta da exibição.
 */
import type { PortfolioReturns, ValuePoint } from "./api";
import { percentOf, subtractMoney } from "./decimal";

export const GROWTH_PERIODS = [
  { months: 1, label: "1 mês" },
  { months: 3, label: "3 meses" },
  { months: 6, label: "6 meses" },
  { months: 12, label: "12 meses" },
  { months: 24, label: "24 meses" },
  { months: null, label: "Tudo" },
] as const;

/** O mesmo dia, `months` meses antes (o dia 31 cai no último dia do mês, se não existir). */
export function monthsBefore(isoDate: string, months: number): string {
  const [year, month, day] = isoDate.split("-").map(Number);
  const target = year * 12 + (month - 1) - months;
  const startYear = Math.floor(target / 12);
  const startMonth = (target % 12) + 1;
  const last = new Date(Date.UTC(startYear, startMonth, 0)).getUTCDate();
  return `${startYear}-${String(startMonth).padStart(2, "0")}-${String(Math.min(day, last)).padStart(2, "0")}`;
}

export type Growth = {
  label: string;
  /** De quando a conta parte. */
  since: string;
  /** Quanto o valor mudou: `contributed` + `appreciation`. */
  change: string;
  /** Em % do valor no começo; nulo quando ele era zero. */
  pct: string | null;
  /** Compras menos vendas no período. */
  contributed: string;
  /** O que os preços fizeram, inclusive o lucro do que foi vendido. */
  appreciation: string;
  income: string;
};

/** Um período só entra quando a série o cobre inteiro; "Tudo" parte do zero. */
export function growthRows(points: readonly ValuePoint[]): Growth[] {
  const last = points.at(-1);
  if (!last || points.length < 2) return [];
  return GROWTH_PERIODS.flatMap(({ months, label }) => {
    const start = months === null ? null : monthsBefore(last.date, months);
    const base = start === null ? null : points.findLast((point) => point.date <= start);
    if (base === undefined) return [];
    const from = base ?? { market_value: "0.00", contributed: "0.00", income: "0.00" };
    const change = subtractMoney(last.market_value, from.market_value);
    const contributed = subtractMoney(last.contributed, from.contributed);
    return {
      label,
      since: base?.date ?? points[0].date,
      change,
      pct: base ? percentOf(change, base.market_value, 2) : null,
      contributed,
      appreciation: subtractMoney(change, contributed),
      income: subtractMoney(last.income, from.income),
    };
  });
}

/** Rentabilidade dos últimos `months` meses; nula quando a série é mais curta. */
export function returnOver(
  data: Pick<PortfolioReturns, "points">,
  months: number,
): { pct: string; cdi: string | null } | null {
  const last = data.points.at(-1);
  if (!last) return null;
  const start = monthsBefore(last.date, months);
  const base = data.points.findLast((point) => point.date <= start);
  if (!base) return null;
  const between = (to: string | null, from: string | null) =>
    to === null || from === null || !(Number(from) > 0)
      ? null
      : ((Number(to) / Number(from) - 1) * 100).toFixed(2);
  const pct = between(last.portfolio, base.portfolio);
  return pct === null ? null : { pct, cdi: between(last.cdi, base.cdi) };
}
