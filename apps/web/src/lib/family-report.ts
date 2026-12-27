/** Relatório do mês para a família (ADR 0047): escolhe e compara o que a API manda. */
import type { FamilyReport } from "./api";
import { subtractMoney } from "./decimal";

/** Quanto o patrimônio mudou desde o mês anterior; nulo sem os dois. */
export function worthChange({ worth, previous }: FamilyReport): string | null {
  return worth && previous ? subtractMoney(worth.total, previous.total) : null;
}

/**
 * O número que mede cada meta, ou nulo quando ele enganaria: patrimônio sem as contas ou com
 * dólar de fora pareceria mais longe da meta do que está.
 */
export function goalCurrent(kind: "net_worth" | "passive_income", report: FamilyReport) {
  if (report.has_dollars) return null;
  if (kind === "passive_income") return report.monthly_income;
  return report.worth && report.worth.accounts !== null ? report.worth.total : null;
}
