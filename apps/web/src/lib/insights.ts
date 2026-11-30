/**
 * Visão consolidada (plano 2026-11-30, fase 1): patrimônio líquido, taxa de poupança,
 * reserva medida em meses de gasto e quanto dos gastos os proventos cobrem. Sem conta
 * com `number`: tudo em centavos (`decimal.ts`), a partir das respostas que já existem.
 */
import { divideMoney, percentOf, ratio, subtractMoney, sumMoney } from "./decimal";
import type { FinanceMonthFlow } from "./finance";
import type { CurrencyCode } from "./format";

const ZERO = /^-?0(\.0+)?$/;

function isZero(value: string): boolean {
  return ZERO.test(value);
}

/** Os meses já fechados (antes de `current`) de uma moeda: o mês em curso puxaria a média. */
export function closedMonths(
  trend: FinanceMonthFlow[],
  currency: CurrencyCode,
  current: string,
): FinanceMonthFlow[] {
  return trend.filter((f) => f.currency === currency && f.month < current);
}

/** (receitas − gastos) ÷ receitas, em %, somando os meses; `null` sem receita. */
export function savingsRate(flows: FinanceMonthFlow[]): string | null {
  const income = sumMoney(flows.map((f) => f.income));
  if (isZero(income) || income.startsWith("-")) return null;
  return percentOf(subtractMoney(income, sumMoney(flows.map((f) => f.expense))), income);
}

function withMovement(flows: FinanceMonthFlow[]): FinanceMonthFlow[] {
  return flows.filter((f) => !isZero(f.income) || !isZero(f.expense));
}

/** Quantos meses tiveram algum movimento (os que entram nas médias). */
export function activeMonths(flows: FinanceMonthFlow[]): number {
  return withMovement(flows).length;
}

/** Gasto médio dos meses com movimento; `null` se nada saiu. */
export function averageExpense(flows: FinanceMonthFlow[]): string | null {
  const active = withMovement(flows);
  const total = sumMoney(active.map((f) => f.expense));
  if (active.length === 0 || isZero(total) || total.startsWith("-")) return null;
  return divideMoney(total, active.length);
}

/** Quantos meses de gasto real a reserva cobre (uma casa). */
export function reserveMonths(reserve: string, average: string | null): string | null {
  return average === null ? null : ratio(reserve, average, 1);
}

/** Média mensal dos proventos ÷ gasto médio, em %. */
export function incomeCoverage(monthlyIncome: string, average: string | null): string | null {
  return average === null ? null : percentOf(monthlyIncome, average);
}

export type NetWorthPart = {
  key: "investments" | "reserve" | "cash" | "cards";
  label: string;
  amount: string;
};

/**
 * Investimentos + reserva + contas + cartões (saldo com sinal). `parts` são os bens
 * (positivos, para a barra); `debts` o que se deve, em valor positivo: faturas e conta no
 * negativo. Partes zeradas ficam fora.
 */
export function netWorth(input: {
  investments: string;
  reserve: string;
  cash: string;
  cards: string;
}): { total: string; parts: NetWorthPart[]; debts: NetWorthPart[] } {
  const all: NetWorthPart[] = [
    { key: "investments", label: "Investimentos", amount: input.investments },
    { key: "reserve", label: "Reserva", amount: input.reserve },
    {
      key: "cash",
      label: input.cash.startsWith("-") ? "Contas no negativo" : "Contas",
      amount: input.cash,
    },
    {
      key: "cards",
      label: input.cards.startsWith("-") ? "Faturas de cartão" : "Crédito nos cartões",
      amount: input.cards,
    },
  ];
  const live = all.filter((p) => !isZero(p.amount));
  return {
    total: sumMoney(all.map((p) => p.amount)),
    parts: live.filter((p) => !p.amount.startsWith("-")),
    debts: live
      .filter((p) => p.amount.startsWith("-"))
      .map((p) => ({ ...p, amount: p.amount.slice(1) })),
  };
}

const MONTHS_COUNT = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 1 });

/** "4.2" → "4,2" (meses de reserva; `number` só para formatar a razão, não dinheiro). */
export function formatMonthsCount(months: string): string {
  return MONTHS_COUNT.format(Number(months));
}

const RATE = new Intl.NumberFormat("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });

/** Percentual de uma casa ("25.9" → "25,9%"), como sai de `percentOf`. */
export function formatRate(value: string, hidden: boolean): string {
  return hidden ? "•••••" : `${RATE.format(Number(value))}%`;
}

/** "1.0" → "1 mês", "4.2" → "4,2 meses" (menos de dois é singular). */
export function monthsLabel(months: string): string {
  const value = Number(months);
  return `${formatMonthsCount(months)} ${Math.abs(value) < 2 ? "mês" : "meses"}`;
}
