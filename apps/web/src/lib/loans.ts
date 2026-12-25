import type { Loan, LoanOutcome } from "./api";
import { sumMoney } from "./decimal";
import { toChartNumber } from "./format";
import { count } from "./plural";

/** O que as dívidas em aberto somam; `null` sem nenhuma. */
export function loanTotals(loans: Loan[]) {
  const open = loans.filter((loan) => loan.next_payment !== null);
  if (open.length === 0) return null;
  return {
    balance: sumMoney(open.map((loan) => loan.balance)),
    payment: sumMoney(open.map((loan) => loan.next_payment ?? "0.00")),
    interest: sumMoney(open.map((loan) => loan.interest_left)),
  };
}

/** "12,68" a partir de "12.68", sem zeros sobrando. */
export function ratePct(value: string): string {
  const text = value.includes(".") ? value.replace(/\.?0+$/, "") : value;
  return text.replace(".", ",");
}

/** "1 ano e 3 meses", "8 meses". */
export function duration(months: number): string {
  const years = Math.floor(months / 12);
  const rest = months % 12;
  if (years === 0) return count(rest, "mês", "meses");
  const text = count(years, "ano", "anos");
  return rest === 0 ? text : `${text} e ${count(rest, "mês", "meses")}`;
}

/** Quantos meses antes a dívida acaba. */
export const monthsSooner = (left: number, outcome: LoanOutcome) => left - outcome.months;

/**
 * Abater a dívida rende a taxa dela; o investimento, a taxa líquida que a pessoa informou. As
 * duas ao ano e já com duas casas. `null` sem o rendimento.
 */
export function prepayOrInvest(
  loanYearlyPct: string,
  investYearlyPct: string | null,
): "prepay" | "invest" | "same" | null {
  if (investYearlyPct === null) return null;
  const loan = toChartNumber(loanYearlyPct);
  const invest = toChartNumber(investYearlyPct);
  if (loan === invest) return "same";
  return loan > invest ? "prepay" : "invest";
}
