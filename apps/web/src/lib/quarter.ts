/**
 * Revisão do trimestre (ideia D4): o último trimestre fechado, a rentabilidade dos três
 * meses juntos e o dinheiro do dia a dia contra o trimestre anterior.
 */
import type { PortfolioReturns } from "./api";
import { subtractMoney, sumMoney } from "./decimal";
import { type FinanceMonthFlow, shiftMonth } from "./finance";
import { indexPct } from "./returns";

export type Quarter = {
  /** "2026-T3": a chave das marcas de "conferi". */
  key: string;
  /** "3º trimestre de 2026". */
  label: string;
  /** Os três meses, do primeiro ao último (AAAA-MM). */
  months: string[];
};

function quarterOf(lastMonth: string): Quarter {
  const [year, month] = lastMonth.split("-").map(Number);
  return {
    key: `${year}-T${month / 3}`,
    label: `${month / 3}º trimestre de ${year}`,
    months: [shiftMonth(lastMonth, -2), shiftMonth(lastMonth, -1), lastMonth],
  };
}

/** O último trimestre que já fechou em `month` (o mês de hoje, AAAA-MM). */
export function closedQuarter(month: string): Quarter {
  const inQuarter = (Number(month.slice(5, 7)) - 1) % 3;
  return quarterOf(shiftMonth(month, -inQuarter - 1));
}

export const shiftQuarter = (quarter: Quarter, delta: number): Quarter =>
  quarterOf(shiftMonth(quarter.months[2], delta * 3));

const BASE = BigInt(1000000); // índice 100 com 4 casas
const pctUnits = (pct: string) => {
  const [whole, fraction = ""] = pct.replace("-", "").split(".");
  const units = BigInt(whole + fraction.padEnd(4, "0").slice(0, 4));
  return pct.startsWith("-") ? -units : units;
};

/** Os % dos meses juntos, um sobre o outro ("1.00" e "1.00" dão "2.01"). */
export function compound(pcts: string[]): string {
  const index = pcts.reduce((now, pct) => (now * (BASE + pctUnits(pct))) / BASE, BASE);
  const text = index.toString().padStart(5, "0");
  return indexPct(`${text.slice(0, -4)}.${text.slice(-4)}`);
}

/** A bolsa e o CDI no trimestre; `null` sem bolsa em nenhum dos meses. */
export function quarterReturn(
  months: Pick<PortfolioReturns["months"][number], "month" | "portfolio" | "cdi">[],
  quarter: Quarter,
): { portfolio: string; cdi: string | null; months: number } | null {
  const mine = months.filter((item) => quarter.months.includes(item.month));
  if (mine.length === 0) return null;
  const cdi = mine.map((item) => item.cdi).filter((pct): pct is string => pct !== null);
  return {
    portfolio: compound(mine.map((item) => item.portfolio)),
    cdi: cdi.length === mine.length ? compound(cdi) : null,
    months: mine.length,
  };
}

export type QuarterMoney = { income: string; expense: string; leftover: string };

/** O que entrou, saiu e sobrou nos três meses, em reais; `null` sem nenhum movimento. */
export function quarterMoney(trend: FinanceMonthFlow[], quarter: Quarter): QuarterMoney | null {
  const mine = trend.filter((f) => f.currency === "BRL" && quarter.months.includes(f.month));
  const income = sumMoney(mine.map((f) => f.income));
  const expense = sumMoney(mine.map((f) => f.expense));
  if (income === "0.00" && expense === "0.00") return null;
  return { income, expense, leftover: subtractMoney(income, expense) };
}

/** Os três meses em reais, em ordem; o mês sem movimento fica zerado. */
export function quarterMonths(
  trend: FinanceMonthFlow[],
  quarter: Quarter,
): (QuarterMoney & { month: string })[] {
  return quarter.months.map((month) => {
    const found = trend.find((f) => f.currency === "BRL" && f.month === month);
    const income = found?.income ?? "0.00";
    const expense = found?.expense ?? "0.00";
    return { month, income, expense, leftover: subtractMoney(income, expense) };
  });
}

/** Proventos em reais já recebidos nos três meses. */
export const quarterIncome = (
  events: { pay_date: string; amount: string; currency: string }[],
  quarter: Quarter,
  today: string,
): string =>
  sumMoney(
    events
      .filter(
        (e) =>
          e.currency === "BRL" &&
          e.pay_date <= today &&
          quarter.months.includes(e.pay_date.slice(0, 7)),
      )
      .map((e) => e.amount),
  );
