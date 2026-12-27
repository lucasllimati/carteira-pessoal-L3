/** O mês contra a média dos meses anteriores: um mês só pode ter sido atípico. */
import { divideMoney, subtractMoney, sumMoney, toCents } from "./decimal";
import type { FinanceMonthFlow } from "./finance";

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
  /** Proventos em reais já recebidos no mês dado. */
  incomeOf: (month: string) => string;
}): { rows: AverageRow[]; months: number } | null {
  const moved = input.trend.filter(
    (f) =>
      f.currency === "BRL" &&
      f.month <= input.month &&
      (toCents(f.income) !== NOTHING || toCents(f.expense) !== NOTHING),
  );
  const now = moved.find((f) => f.month === input.month);
  const before = moved.filter((f) => f.month < input.month);
  if (!now) return null;
  const row = (label: string, pick: (f: FinanceMonthFlow) => string): AverageRow | null => {
    const mean = meanOf(before.map(pick));
    const value = pick(now);
    return mean && { label, now: value, mean: mean.value, diff: subtractMoney(value, mean.value) };
  };
  const rows = [
    row("Entrou", (f) => f.income),
    row("Saiu", (f) => f.expense),
    row("Sobrou", (f) => subtractMoney(f.income, f.expense)),
    row("Proventos", (f) => input.incomeOf(f.month)),
  ].filter((item) => item !== null);
  return rows.length === 0 ? null : { rows, months: before.length };
}
