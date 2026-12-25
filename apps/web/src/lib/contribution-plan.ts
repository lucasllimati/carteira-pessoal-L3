/**
 * Aporte mensal planejado × feito: se cada mês cumpriu o combinado e quantos cumpriram.
 * A soma do mês (bolsa e renda fixa, entradas menos saídas) vem pronta da API.
 */
import type { ContributionMonth } from "./api";
import { divideMoney, subtractMoney, sumMoney, toCents } from "./decimal";

export type MonthOutcome =
  { kind: "no_plan" } | { kind: "kept" } | { kind: "short"; amount: string };

export function monthOutcome(month: ContributionMonth): MonthOutcome {
  if (month.planned === null) return { kind: "no_plan" };
  const missing = subtractMoney(month.planned, month.done);
  return toCents(missing) <= BigInt(0) ? { kind: "kept" } : { kind: "short", amount: missing };
}

/**
 * Aporte médio por mês, para preencher o simulador. Os meses antes do primeiro movimento
 * não contam (quem começou há 4 meses divide por 4); um mês parado no meio, sim. Sem
 * movimento, ou se saiu mais do que entrou: `null`. Passe só meses fechados.
 */
export function averageContribution(
  months: Pick<ContributionMonth, "done" | "stocks" | "holdings">[],
): { perMonth: string; months: number } | null {
  const zero = BigInt(0);
  const first = months.findIndex((m) => toCents(m.stocks) !== zero || toCents(m.holdings) !== zero);
  if (first === -1) return null;
  const counted = months.slice(first);
  const total = sumMoney(counted.map((m) => m.done));
  if (toCents(total) <= zero) return null;
  return { perMonth: divideMoney(total, counted.length), months: counted.length };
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
