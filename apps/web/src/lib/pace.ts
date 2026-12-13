/**
 * O ritmo real (plano 2026-12-11, 8.x): quanto dinheiro novo entrou por mês nos últimos
 * 12 meses (para preencher o simulador) e, no ritmo de crescimento do patrimônio, em que
 * mês a meta chega. Contas em centavos (`decimal.ts`); só o número de meses é `number`.
 */
import { divideMoney, subtractMoney, toCents } from "./decimal";
import { shiftMonth } from "./finance";

const WINDOW = 12;
/** Mais longe que isso (50 anos) não é previsão, é palpite. */
const MAX_MONTHS = 600;

const monthIndex = (date: string) => Number(date.slice(0, 4)) * 12 + Number(date.slice(5, 7));

/** Meses inteiros entre duas datas ISO (o mês só conta quando o dia chega). */
function monthsBetween(from: string, to: string): number {
  const whole = monthIndex(to) - monthIndex(from);
  return Number(to.slice(8, 10)) < Number(from.slice(8, 10)) ? whole - 1 : whole;
}

/**
 * Aporte médio por mês: o dinheiro novo acumulado (`contributed` da série de valor) de hoje
 * menos o de 12 meses atrás, dividido pelos meses. Com menos de um ano de histórico, conta
 * do zero, desde o primeiro ponto. Sem um mês inteiro ou sem dinheiro novo líquido: `null`.
 */
export function averageNewMoney(
  points: { date: string; contributed: string }[],
  today: string,
): { perMonth: string; months: number } | null {
  const last = points.at(-1);
  if (!last) return null;
  const cutoff = `${Number(today.slice(0, 4)) - 1}${today.slice(4)}`;
  const before = points.filter((p) => p.date <= cutoff).at(-1);
  const base = before ?? { date: points[0].date, contributed: "0.00" };
  const months = monthsBetween(base.date, today);
  if (months < 1) return null;
  const added = subtractMoney(last.contributed, base.contributed);
  if (toCents(added) <= BigInt(0)) return null;
  return { perMonth: divideMoney(added, months), months };
}

/**
 * Em que mês a meta chega se o patrimônio seguir crescendo como nos últimos 12 meses (ou
 * desde o primeiro mês, se o histórico for menor). Sem crescimento ou além de 50 anos, o
 * mês fica `null`; com menos de dois meses de histórico, nada.
 */
export function goalArrival(
  points: { month: string; total: string }[],
  missing: string,
  currentMonth: string,
): { perMonth: string; months: number; month: string | null } | null {
  const last = points.at(-1);
  if (!last || points.length < 2) return null;
  const cutoff = shiftMonth(last.month, -WINDOW);
  const base = points.filter((p) => p.month <= cutoff).at(-1) ?? points[0];
  const months = monthIndex(last.month) - monthIndex(base.month);
  if (months < 1) return null;
  const perMonth = divideMoney(subtractMoney(last.total, base.total), months);
  const step = toCents(perMonth);
  if (step <= BigInt(0)) return { perMonth, months, month: null };
  const needed = (toCents(missing) + step - BigInt(1)) / step;
  if (needed > BigInt(MAX_MONTHS)) return { perMonth, months, month: null };
  return { perMonth, months, month: shiftMonth(currentMonth, Number(needed)) };
}
