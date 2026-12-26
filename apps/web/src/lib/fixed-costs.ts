/**
 * Gastos fixos (os recorrentes cadastrados em Finanças) contra os variáveis, e quais contas os
 * proventos já pagam. Em reais, contas em centavos (`decimal.ts`).
 */
import type { Recurring } from "./api";
import { divideMoney, percentOf, subtractMoney, sumMoney, toCents } from "./decimal";
import { type FinanceMonthFlow, shiftMonth } from "./finance";
import type { CurrencyCode } from "./format";

const ZERO = BigInt(0);
const serial = (month: string) => Number(month.slice(0, 4)) * 12 + Number(month.slice(5, 7));
const spent = (amount: string) => amount.replace("-", "");

export type Bill = { id: string; name: string; amount: string };

/** Só gastos em contas em reais. */
function expenses(
  recurring: Recurring[],
  accounts: { id: string; currency: CurrencyCode }[],
): Recurring[] {
  const reais = new Set(accounts.filter((a) => a.currency === "BRL").map((a) => a.id));
  return recurring.filter((r) => r.amount.startsWith("-") && reais.has(r.account_id));
}

/** As contas fixas que caem no mês, da maior para a menor. */
export function billsIn(
  recurring: Recurring[],
  accounts: { id: string; currency: CurrencyCode }[],
  month: string,
): Bill[] {
  return expenses(recurring, accounts)
    .filter(
      (r) =>
        r.start <= month &&
        (r.end === null || month <= r.end) &&
        (serial(month) - serial(r.start)) % r.every_months === 0,
    )
    .map((r) => ({ id: r.id, name: r.description, amount: spent(r.amount) }))
    .sort((a, b) => Number(toCents(b.amount) - toCents(a.amount)));
}

export type FixedCosts = {
  bills: Bill[];
  fixed: string;
  /** % da receita média dos meses fechados com receita; `null` sem nenhuma. */
  shareOfIncome: string | null;
  /** O mesmo mês do ano anterior; `null` se nada era fixo nele. */
  yearAgo: string | null;
  /** Gasto do mês menos o fixo; `null` com o mês em curso ou se faltar gasto lançado. */
  variable: string | null;
};

export function fixedCosts(input: {
  recurring: Recurring[];
  accounts: { id: string; currency: CurrencyCode }[];
  month: string;
  /** AAAA-MM de hoje. */
  current: string;
  trend: FinanceMonthFlow[];
  closed: FinanceMonthFlow[];
}): FixedCosts {
  const total = (month: string) =>
    sumMoney(billsIn(input.recurring, input.accounts, month).map((b) => b.amount));
  const fixed = total(input.month);
  const before = total(shiftMonth(input.month, -12));
  const incomes = input.closed
    .filter((f) => f.currency === "BRL" && toCents(f.income) > ZERO)
    .map((f) => f.income);
  const flow = input.trend.find((f) => f.currency === "BRL" && f.month === input.month);
  const variable = flow ? subtractMoney(flow.expense, fixed) : null;
  return {
    bills: billsIn(input.recurring, input.accounts, input.month),
    fixed,
    shareOfIncome:
      incomes.length === 0
        ? null
        : percentOf(fixed, divideMoney(sumMoney(incomes), incomes.length)),
    yearAgo: toCents(before) === ZERO ? null : before,
    variable:
      variable !== null && input.month < input.current && toCents(variable) >= ZERO
        ? variable
        : null,
  };
}

/** Quanto cada conta fixa em vigor custa por mês (a anual, dividida por 12). */
export function monthlyBills(
  recurring: Recurring[],
  accounts: { id: string; currency: CurrencyCode }[],
  month: string,
): Bill[] {
  return expenses(recurring, accounts)
    .filter((r) => r.start <= month && (r.end === null || month <= r.end))
    .map((r) => ({
      id: r.id,
      name: r.description,
      amount: divideMoney(spent(r.amount), r.every_months),
    }));
}

export type CoveredBill = Bill & {
  state: "paid" | "part" | "open";
  /** Quanto falta. */ missing: string;
};

/** Da conta mais barata para a mais cara: quais a renda mensal já paga inteiras. */
export function coveredBills(bills: Bill[], perMonth: string): CoveredBill[] {
  let left = toCents(perMonth) > ZERO ? perMonth : "0.00";
  return bills
    .filter((b) => toCents(b.amount) > ZERO)
    .sort((a, b) => Number(toCents(a.amount) - toCents(b.amount)) || a.name.localeCompare(b.name))
    .map((bill) => {
      const after = subtractMoney(left, bill.amount);
      if (toCents(after) >= ZERO) {
        left = after;
        return { ...bill, state: "paid" as const, missing: "0.00" };
      }
      const state = toCents(left) > ZERO ? ("part" as const) : ("open" as const);
      left = "0.00";
      return { ...bill, state, missing: after.slice(1) };
    });
}
