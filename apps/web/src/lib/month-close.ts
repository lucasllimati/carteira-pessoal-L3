/**
 * Fechamento do mês (plano 2026-11-30, fase 6): o que aconteceu num mês, em reais, a
 * partir do que a API já entrega (aportes por mês, proventos e a série de Finanças).
 * Contas em centavos (`decimal.ts`).
 */
import { percentOf, subtractMoney, sumMoney } from "./decimal";
import type { FinanceMonthFlow } from "./finance";
import type { CurrencyCode } from "./format";

type Flow = {
  month: string;
  currency: CurrencyCode;
  bought: string;
  sold: string;
  invested: string;
};
type Income = { pay_date: string; ticker: string; amount: string; currency: CurrencyCode };

export type MonthClose = {
  bought: string;
  sold: string;
  /** Compras − vendas do mês. */
  netContribution: string;
  /** Valor aplicado no fim do mês (custo das posições). */
  invested: string | null;
  income: string;
  incomeByTicker: { ticker: string; amount: string }[];
  /** Finanças: `null` sem a série do mês. */
  earned: string | null;
  spent: string | null;
  leftover: string | null;
  /** % do que entrou que sobrou. */
  savingsRate: string | null;
  /** % da sobra que virou aporte líquido na bolsa. */
  investedOfLeftover: string | null;
};

const ZERO = /^-?0(\.0+)?$/;

export function monthClose(input: {
  month: string;
  history: Flow[];
  income: Income[];
  trend: FinanceMonthFlow[];
}): MonthClose {
  const flow = input.history.find((f) => f.month === input.month && f.currency === "BRL");
  const bought = flow?.bought ?? "0.00";
  const sold = flow?.sold ?? "0.00";
  const netContribution = subtractMoney(bought, sold);
  const paid = input.income.filter(
    (e) => e.currency === "BRL" && e.pay_date.startsWith(`${input.month}-`),
  );
  const byTicker = new Map<string, string[]>();
  for (const e of paid) byTicker.set(e.ticker, [...(byTicker.get(e.ticker) ?? []), e.amount]);
  const incomeByTicker = [...byTicker.entries()]
    .map(([ticker, amounts]) => ({ ticker, amount: sumMoney(amounts) }))
    .sort((a, b) => Number(b.amount) - Number(a.amount));
  const finance = input.trend.find((f) => f.month === input.month && f.currency === "BRL");
  const leftover = finance ? subtractMoney(finance.income, finance.expense) : null;
  const positiveLeftover = leftover !== null && !leftover.startsWith("-") && !ZERO.test(leftover);
  return {
    bought,
    sold,
    netContribution,
    invested: flow?.invested ?? null,
    income: sumMoney(paid.map((e) => e.amount)),
    incomeByTicker,
    earned: finance?.income ?? null,
    spent: finance?.expense ?? null,
    leftover,
    savingsRate:
      finance && !ZERO.test(finance.income) && leftover !== null
        ? percentOf(leftover, finance.income)
        : null,
    investedOfLeftover:
      positiveLeftover && leftover !== null ? percentOf(netContribution, leftover) : null,
  };
}
