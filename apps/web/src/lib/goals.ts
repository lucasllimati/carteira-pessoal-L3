/** Metas salvas: o quanto falta e o ritmo até o mês-alvo. Contas em centavos. */
import { divideMoney, percentOf, subtractMoney } from "./decimal";
import { formatMoney } from "./format";
import { pick } from "./plural";

const isNegative = (value: string) => value.startsWith("-") && !/^-0(\.0+)?$/.test(value);

export function goalProgress(
  current: string,
  target: string,
  targetMonth: string | null,
  today: string,
) {
  const have = isNegative(current) ? "0.00" : current;
  const left = subtractMoney(target, have);
  const reached = left === "0.00" || isNegative(left);
  const missing = reached ? "0.00" : left;
  const index = (month: string) => Number(month.slice(0, 4)) * 12 + Number(month.slice(5, 7));
  const until = targetMonth === null ? null : index(targetMonth) - index(today);
  const months = until !== null && until > 0 ? until : null;
  return {
    pct: percentOf(have, target) ?? "0.0",
    missing,
    months,
    perMonth: months !== null && !reached ? divideMoney(missing, months) : null,
    reached,
    // No próprio mês-alvo ainda dá tempo: vence, mas não está atrasado.
    dueNow: !reached && until === 0,
    late: !reached && until !== null && until < 0,
  };
}

/**
 * O ritmo até o mês-alvo em uma frase. Só a meta de patrimônio vira "R$ X por mês":
 * na de renda passiva o que falta é renda mensal, e dividir esse número pelos meses
 * pareceria um aporte (o aporte depende do rendimento, que o simulador da Análise usa).
 */
export function goalPace(
  kind: "net_worth" | "passive_income",
  progress: ReturnType<typeof goalProgress>,
): string | null {
  if (progress.perMonth === null || progress.months === null) return null;
  if (kind === "passive_income") return "para saber quanto aportar, use o simulador da Análise";
  return `${formatMoney(progress.perMonth, "BRL", false)} por mês ${pick(progress.months, "no próximo mês", `nos próximos ${progress.months} meses`)}`;
}
