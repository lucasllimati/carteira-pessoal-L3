/** O mês contra a média dos meses anteriores: um mês só pode ter sido atípico. */
import { divideMoney, subtractMoney, sumMoney, toCents } from "./decimal";
import { type FinanceMonthFlow, shiftMonth } from "./finance";

const MIN_MONTHS = 2; // com um mês só, já existe "mês anterior"
const NOTHING = BigInt(0);

export type Mean = { value: string; months: number };

export const meanOf = (values: string[]): Mean | null =>
  values.length < MIN_MONTHS
    ? null
    : { value: divideMoney(sumMoney(values), values.length), months: values.length };

/** "R$ 10,00 a mais" ou "a menos"; `null` quando não mudou nada. */
export function moreOrLess(diff: string, money: (value: string) => string): string | null {
  const cents = toCents(diff);
  if (cents === NOTHING) return null;
  return cents > NOTHING ? `${money(diff)} a mais` : `${money(diff.slice(1))} a menos`;
}

export type AverageRow = { label: string; now: string; mean: string; diff: string };

/**
 * Entrou, saiu, sobrou e proventos do mês contra a média dos meses anteriores da série que
 * tiveram movimento em Finanças. `null` sem o mês na série ou com menos de dois meses antes.
 */
export function monthAverages(input: {
  month: string;
  trend: FinanceMonthFlow[];
  /** Os 12 meses antes do mês: daqui sai o mesmo mês do ano passado. */
  closed?: FinanceMonthFlow[];
  /** Proventos em reais já recebidos no mês dado. */
  incomeOf: (month: string) => string;
}): {
  rows: AverageRow[];
  months: number;
  /** O mesmo mês do ano passado, na ordem das linhas; `null` sem movimento nele. */
  yearAgo: { month: string; values: string[] } | null;
} | null {
  const hasMoved = (f: FinanceMonthFlow) =>
    f.currency === "BRL" && (toCents(f.income) !== NOTHING || toCents(f.expense) !== NOTHING);
  const moved = input.trend.filter((f) => f.month <= input.month && hasMoved(f));
  const now = moved.find((f) => f.month === input.month);
  const before = moved.filter((f) => f.month < input.month);
  if (!now) return null;
  const row = (label: string, pick: (f: FinanceMonthFlow) => string): AverageRow | null => {
    const mean = meanOf(before.map(pick));
    const value = pick(now);
    return mean && { label, now: value, mean: mean.value, diff: subtractMoney(value, mean.value) };
  };
  const picks: [string, (f: FinanceMonthFlow) => string][] = [
    ["Entrou", (f) => f.income],
    ["Saiu", (f) => f.expense],
    ["Sobrou", (f) => subtractMoney(f.income, f.expense)],
    ["Proventos", (f) => input.incomeOf(f.month)],
  ];
  const rows = picks.map(([label, pick]) => row(label, pick)).filter((item) => item !== null);
  const past = shiftMonth(input.month, -12);
  const old = (input.closed ?? []).find((f) => f.month === past && hasMoved(f));
  const yearAgo = old ? { month: past, values: picks.map(([, pick]) => pick(old)) } : null;
  return rows.length === 0 ? null : { rows, months: before.length, yearAgo };
}
