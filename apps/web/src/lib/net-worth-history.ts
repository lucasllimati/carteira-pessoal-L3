/**
 * Patrimônio total mês a mês: prepara as colunas e as variações. As somas vêm prontas
 * da API; aqui só há subtração exata em centavos e conversão para desenhar.
 */
import type { ChartColumn } from "@/components/charts/column-chart";
import type { CurrencySummary, NetWorthPoint } from "@/lib/api";
import { fromCents, toCents } from "@/lib/decimal";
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

export type BridgeRow = { label: string; amount: string };

/**
 * Do total do último mês do histórico até o "Investido hoje", em reais:
 * tira contas, cartões e a reserva (que o investido não conta), põe a valorização das ações pela
 * cotação (o histórico usa o custo) e deixa o resto como "outras diferenças".
 */
export function netWorthBridge(
  last: NetWorthPoint,
  summary: Pick<CurrencySummary, "currency" | "current_value" | "total_cost" | "net_worth">,
  /** Valor da reserva em reais hoje; sem ela, a diferença cai em "outras". */
  reserve = "0.00",
): { rows: BridgeRow[]; other: string } | null {
  if (summary.currency !== "BRL") return null;
  const finance = toCents(last.accounts) + toCents(last.cards);
  const appreciation = toCents(summary.current_value) - toCents(summary.total_cost);
  const reached = toCents(last.total) - finance - toCents(reserve) + appreciation;
  const other = toCents(summary.net_worth) - reached;
  return {
    rows: [
      { label: "Contas e cartões (o investido não conta)", amount: fromCents(-finance) },
      ...(toCents(reserve) === BigInt(0)
        ? []
        : [
            {
              label: "Reserva de emergência (o investido não conta)",
              amount: fromCents(-toCents(reserve)),
            },
          ]),
      {
        label: "Valorização das ações pela cotação (o histórico usa o custo)",
        amount: fromCents(appreciation),
      },
    ],
    other: fromCents(other),
  };
}
