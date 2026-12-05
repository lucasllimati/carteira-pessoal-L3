/** Metas salvas: o quanto falta e o ritmo até o mês-alvo. Contas em centavos. */
import { divideMoney, percentOf, subtractMoney } from "./decimal";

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
