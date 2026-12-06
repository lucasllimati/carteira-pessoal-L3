/**
 * Patrimônio total mês a mês: prepara as colunas e as variações. As somas vêm prontas
 * da API; aqui só há subtração exata em centavos e conversão para desenhar.
 */
import type { ChartColumn } from "@/components/charts/column-chart";
import type { NetWorthPoint } from "@/lib/api";
import { subtractMoney } from "@/lib/decimal";
import { formatMoney, formatMonth, formatMonthLong, isNegative, toChartNumber } from "@/lib/format";

export const NET_WORTH_PARTS = [
  "Ações e fundos (pelo custo)",
  "Renda fixa e outros",
  "Contas",
  "Cartões",
];

export const hasNegativeTotal = (points: NetWorthPoint[]) =>
  points.some((p) => isNegative(p.total));

/**
 * Uma coluna por mês. Havendo algum total negativo, são duas séries (a segunda desce
 * abaixo do eixo); senão, uma só.
 */
export function netWorthColumns(points: NetWorthPoint[], hidden: boolean): ChartColumn[] {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  const split = hasNegativeTotal(points);
  return points.map((p) => {
    const total = toChartNumber(p.total);
    const below = isNegative(p.total);
    return {
      key: p.month,
      label: formatMonth(p.month),
      title: formatMonthLong(p.month),
      values: split ? [below ? 0 : total, below ? -total : 0] : [total],
      texts: split
        ? [money(below ? "0.00" : p.total), money(below ? p.total : "0.00")]
        : [money(p.total)],
      extras: [p.invested, p.holdings, p.accounts, p.cards].map(money),
    };
  });
}

export function netWorthChange(
  points: NetWorthPoint[],
): { month: string; period: string; since: string } | null {
  if (points.length < 2) return null;
  const last = points[points.length - 1];
  return {
    month: subtractMoney(last.total, points[points.length - 2].total),
    period: subtractMoney(last.total, points[0].total),
    since: points[0].month,
  };
}

const SOURCES = [
  ["invested", "ações e fundos"],
  ["holdings", "renda fixa e outros"],
  ["accounts", "contas"],
  ["cards", "cartões"],
] as const;

/**
 * Fontes que só aparecem depois do primeiro mês (conta ou investimento cadastrado mais
 * tarde): o salto que elas causam é cadastro, não rendimento.
 */
export function lateSources(points: NetWorthPoint[]): { label: string; month: string }[] {
  const found: { label: string; month: string }[] = [];
  for (const [key, label] of SOURCES) {
    const first = points.findIndex((p) => Number(p[key]) !== 0);
    if (first > 0) found.push({ label, month: points[first].month });
  }
  return found.sort((a, b) => a.month.localeCompare(b.month));
}
