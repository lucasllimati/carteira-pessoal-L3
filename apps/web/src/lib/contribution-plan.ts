/**
 * Aporte mensal planejado × feito: se cada mês cumpriu o combinado e quantos cumpriram.
 * A soma do mês (bolsa e renda fixa, entradas menos saídas) vem pronta da API.
 */
import type { ContributionMonth } from "./api";
import { subtractMoney, toCents } from "./decimal";

export type MonthOutcome =
  { kind: "no_plan" } | { kind: "kept" } | { kind: "short"; amount: string };

export function monthOutcome(month: ContributionMonth): MonthOutcome {
  if (month.planned === null) return { kind: "no_plan" };
  const missing = subtractMoney(month.planned, month.done);
  return toCents(missing) <= BigInt(0) ? { kind: "kept" } : { kind: "short", amount: missing };
}

/** O mês em curso separado dos fechados (o mais recente primeiro): ele ainda pode cumprir. */
export function contributionSummary(months: ContributionMonth[]) {
  const current = months.at(-1);
  if (!current) return null;
  const past = months.slice(0, -1).reverse();
  const withPlan = past.filter((m) => m.planned !== null);
  return {
    current,
    past,
    planned: withPlan.length,
    kept: withPlan.filter((m) => monthOutcome(m).kind === "kept").length,
  };
}
