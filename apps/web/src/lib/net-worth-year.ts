/** O patrimônio todo no começo e no fim do ano, por parte, para o Relatório anual. */
import type { NetWorthPoint } from "./api";
import { subtractMoney, sumMoney } from "./decimal";

export type YearPart = { label: string; start: string | null; end: string; diff: string | null };

const PARTS: [string, (point: NetWorthPoint) => string][] = [
  ["Ações e fundos, pelo custo", (p) => p.invested],
  ["Renda fixa, Tesouro e reserva", (p) => p.holdings],
  // O cartão é dívida: entra junto das contas, já descontado.
  ["Contas, menos os cartões", (p) => sumMoney([p.accounts, p.cards])],
  ["Total", (p) => p.total],
];

/** `null` sem o mês final na série; `start` nulo quando ainda não havia histórico. */
export function netWorthYear(
  history: NetWorthPoint[],
  year: number,
  today: string,
): YearPart[] | null {
  const last = [`${year}-12`, today.slice(0, 7)].sort()[0];
  const end = history.find((p) => p.month === last);
  if (!end) return null;
  const start = history.find((p) => p.month === `${year - 1}-12`) ?? null;
  return PARTS.map(([label, of]) => {
    const now = of(end);
    const before = start && of(start);
    return {
      label,
      start: before,
      end: now,
      diff: before === null ? null : subtractMoney(now, before),
    };
  });
}
