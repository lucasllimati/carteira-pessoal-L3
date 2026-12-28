/**
 * "O salário caiu": quando a renda do mês chegou e o aporte combinado ainda não foi feito, quanto
 * falta aportar. Só avisa; o que comprar sai do plano da carteira.
 */
import type { ContributionMonth, FinanceSummary } from "./api";
import { monthOutcome } from "./contribution-plan";
import { percentOfMoney, toCents } from "./decimal";
import { averageIncome, closedMonths } from "./insights";

/** A partir de metade da renda média, o dinheiro do mês é dado como chegado. */
const HALF = 5000;

/** A renda do mês em reais, se já chegou; `null` antes disso ou sem meses fechados para comparar. */
export function arrivedIncome(
  summary: Pick<FinanceSummary, "month" | "trend" | "closed">,
): string | null {
  const average = averageIncome(closedMonths(summary.closed, "BRL", summary.month));
  if (average === null) return null;
  const income = summary.trend.find(
    (f) => f.currency === "BRL" && f.month === summary.month,
  )?.income;
  if (income === undefined) return null;
  return toCents(income) >= toCents(percentOfMoney(average, HALF)) ? income : null;
}

/**
 * Quanto falta do aporte combinado deste mês e, se saiu mais do que entrou nos investimentos,
 * quanto saiu (entra no que falta); `null` sem combinado ou já cumprido.
 */
export function missingContribution(
  plan: readonly { currency: string; months: ContributionMonth[] }[],
  month: string,
): { missing: string; out: string | null } | null {
  const current = plan.find((c) => c.currency === "BRL")?.months.find((m) => m.month === month);
  if (!current) return null;
  const outcome = monthOutcome(current);
  if (outcome.kind !== "short") return null;
  return {
    missing: outcome.amount,
    out: current.done.startsWith("-") ? current.done.slice(1) : null,
  };
}
