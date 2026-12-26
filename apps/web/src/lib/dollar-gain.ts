/**
 * Quanto do ganho de um ativo do exterior veio do preço e quanto veio do dólar, em reais. O
 * dólar ganha sobre o que foi aplicado; o preço, em dólar, vale pelo dólar de hoje. As duas
 * partes somam o ganho inteiro.
 */
import type { DollarCost, Position } from "./api";
import { convertMoney, fromCents, ratio, subtractMoney, sumMoney, toCents } from "./decimal";

export type DollarGain = {
  ticker: string;
  /** Aplicado em reais, pelo dólar de cada compra. */
  cost: string;
  /** Valor de hoje, em reais. */
  value: string;
  fromPrice: string;
  fromDollar: string;
  total: string;
  /** Dólar médio das compras, "5.1234"; `null` sem custo. */
  averageRate: string | null;
  pending: boolean;
};

const signed = (value: string, rate: string) =>
  value.startsWith("-")
    ? fromCents(-toCents(convertMoney(value.slice(1), rate)))
    : convertMoney(value, rate);

/** Só as posições com cotação e custo; do maior ganho para o menor. */
export function dollarGains(
  positions: readonly Position[],
  costs: readonly DollarCost[],
  rate: string,
): DollarGain[] {
  const known = new Map(costs.map((c) => [c.ticker, c]));
  return positions
    .flatMap((p) => {
      const cost = known.get(p.ticker);
      if (!cost || p.currency !== "USD" || p.market_value === null) return [];
      const value = convertMoney(p.market_value, rate);
      const total = subtractMoney(value, cost.cost_brl);
      const fromPrice = signed(subtractMoney(p.market_value, cost.cost_usd), rate);
      return {
        ticker: p.ticker,
        cost: cost.cost_brl,
        value,
        fromPrice,
        fromDollar: subtractMoney(total, fromPrice),
        total,
        averageRate: ratio(cost.cost_brl, cost.cost_usd, 4),
        pending: cost.cost_pending,
      };
    })
    .sort(
      (a, b) => Number(toCents(b.total) - toCents(a.total)) || a.ticker.localeCompare(b.ticker),
    );
}

/** A soma das linhas; o dólar médio pesa cada ativo pelo que foi aplicado. */
export function dollarGainTotal(rows: readonly DollarGain[], costs: readonly DollarCost[]) {
  const shown = new Set(rows.map((r) => r.ticker));
  const mine = costs.filter((c) => shown.has(c.ticker));
  const of = (key: "cost" | "value" | "fromPrice" | "fromDollar" | "total") =>
    sumMoney(rows.map((r) => r[key]));
  return {
    cost: of("cost"),
    value: of("value"),
    fromPrice: of("fromPrice"),
    fromDollar: of("fromDollar"),
    total: of("total"),
    averageRate: ratio(of("cost"), sumMoney(mine.map((c) => c.cost_usd)), 4),
  };
}
