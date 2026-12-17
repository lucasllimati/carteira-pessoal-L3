/**
 * O ritmo real (plano 2026-12-11, 8.x): quanto dinheiro novo entrou por mês nos últimos
 * 12 meses (para preencher o simulador) e, no ritmo de crescimento do patrimônio, em que
 * mês a meta chega. Contas em centavos (`decimal.ts`); só o número de meses é `number`.
 */
import { divideMoney, subtractMoney, toCents } from "./decimal";
import { shiftMonth } from "./finance";
import { formatMoney, formatMonthLong } from "./format";
import { pick } from "./plural";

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
 * Em que mês a meta de patrimônio chega se ele seguir crescendo como nos últimos 12 meses
 * **fechados** (o mês em curso fica fora do ritmo: está pela metade). Ritmo e o que falta
 * saem da mesma série (`GET /net-worth/history`, bolsa pelo custo), para não misturar o
 * patrimônio a mercado da tela com um crescimento a custo. Com histórico menor, desde o
 * primeiro mês. Sem crescimento ou além de 50 anos, o mês fica `null`; com menos de dois
 * meses fechados, nada.
 */
export function goalArrival(
  points: { month: string; total: string }[],
  target: string,
  currentMonth: string,
): { perMonth: string; months: number; missing: string; month: string | null } | null {
  const latest = points.at(-1);
  const closed = points.filter((p) => p.month < currentMonth);
  const end = closed.at(-1);
  if (!latest || !end || closed.length < 2) return null;
  const cutoff = shiftMonth(end.month, -WINDOW);
  const base = closed.filter((p) => p.month <= cutoff).at(-1) ?? closed[0];
  const months = monthIndex(end.month) - monthIndex(base.month);
  if (months < 1) return null;
  const perMonth = divideMoney(subtractMoney(end.total, base.total), months);
  const missing = subtractMoney(target, latest.total);
  if (toCents(missing) <= BigInt(0)) return { perMonth, months, missing, month: currentMonth };
  const step = toCents(perMonth);
  if (step <= BigInt(0)) return { perMonth, months, missing, month: null };
  const needed = (toCents(missing) + step - BigInt(1)) / step;
  if (needed > BigInt(MAX_MONTHS)) return { perMonth, months, missing, month: null };
  return { perMonth, months, missing, month: shiftMonth(currentMonth, Number(needed)) };
}

/**
 * "No ritmo atual, chega em ..." da meta de patrimônio. Sem ritmo (pouco histórico), `null`.
 * Ritmo e o que falta saem da mesma série mensal, em que a bolsa entra pelo custo.
 * A frase traz valores em reais: só use com os valores visíveis.
 */
export function arrivalText(arrival: ReturnType<typeof goalArrival>): string | null {
  if (!arrival) return null;
  const pace = `o patrimônio cresceu ${formatMoney(arrival.perMonth, "BRL", false)} por mês ${pick(arrival.months, "no último mês fechado", `nos últimos ${arrival.months} meses fechados`)}, com aportes, renda fixa e contas; a bolsa conta pelo custo`;
  if (arrival.month === null) {
    return toCents(arrival.perMonth) <= BigInt(0)
      ? "No ritmo atual, o patrimônio não está crescendo: a meta não tem data."
      : `No ritmo atual (${pace}), levaria mais de 50 anos.`;
  }
  return toCents(arrival.missing) <= BigInt(0)
    ? "Pelo histórico mês a mês, com a bolsa pelo custo, a meta já está batida: o que falta acima vem das cotações de hoje, abaixo do que você pagou."
    : `No ritmo atual (${pace}), chega em ${formatMonthLong(arrival.month)}.`;
}
