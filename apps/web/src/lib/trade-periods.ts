/**
 * Períodos de Compras e vendas: o gráfico de aportes (por mês ou, em períodos longos, por
 * ano) e o filtro do extrato. Somas em centavos (`decimal.ts`).
 */
import type { MonthFlow } from "./api";
import { sumMoney } from "./decimal";
import { shiftMonth } from "./finance";
import { formatMonth, formatMonthLong } from "./format";

export type FlowPeriod = "6m" | "12m" | "24m" | "5y" | "all";
export const FLOW_PERIODS: { value: FlowPeriod; label: string; months: number | null }[] = [
  { value: "6m", label: "6 meses", months: 6 },
  { value: "12m", label: "12 meses", months: 12 },
  { value: "24m", label: "2 anos", months: 24 },
  { value: "5y", label: "5 anos", months: 60 },
  { value: "all", label: "Tudo", months: null },
];
/** Mais colunas que isso não se leem no celular: o gráfico passa a somar por ano. */
const MAX_MONTH_COLUMNS = 24;

/** Os meses do período, dos que a API devolve (seguidos, até o mês de hoje). */
export function flowsIn(flows: MonthFlow[], period: FlowPeriod): MonthFlow[] {
  const months = FLOW_PERIODS.find((p) => p.value === period)?.months ?? null;
  return months === null ? flows : flows.slice(-months);
}

export type FlowColumn = {
  key: string;
  label: string;
  title: string;
  bought: string;
  sold: string;
};

/** Colunas do gráfico: uma por mês ou, com mais de dois anos, uma por ano. */
export function flowColumns(flows: MonthFlow[]): FlowColumn[] {
  if (flows.length <= MAX_MONTH_COLUMNS) {
    return flows.map((f) => ({
      key: f.month,
      label: formatMonth(f.month),
      title: formatMonthLong(f.month),
      bought: f.bought,
      sold: f.sold,
    }));
  }
  const years = new Map<string, MonthFlow[]>();
  for (const flow of flows) {
    const year = flow.month.slice(0, 4);
    years.set(year, [...(years.get(year) ?? []), flow]);
  }
  return [...years.entries()].map(([year, items]) => ({
    key: year,
    label: year,
    // O primeiro ano do período pode entrar pela metade: o título diz desde quando.
    title:
      items[0].month.slice(5) === "01" ? year : `${year}, desde ${formatMonthLong(items[0].month)}`,
    bought: sumMoney(items.map((f) => f.bought)),
    sold: sumMoney(items.map((f) => f.sold)),
  }));
}

/** Filtro do extrato: "all", "6m", "12m" (com o mês em curso) ou um ano ("2020"). */
export function inTradePeriod(day: string, period: string, currentMonth: string): boolean {
  if (period === "all") return true;
  if (period === "6m" || period === "12m") {
    return day.slice(0, 7) > shiftMonth(currentMonth, period === "6m" ? -6 : -12);
  }
  return day.startsWith(`${period}-`);
}

/** Os anos com negociação, do mais novo para o mais antigo. */
export function tradeYears(trades: { trade_date: string }[]): string[] {
  return [...new Set(trades.map((t) => t.trade_date.slice(0, 4)))].sort().reverse();
}
