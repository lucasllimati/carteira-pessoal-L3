import type { Sale, YearCosts } from "@/lib/api";
import { percentOf, sumMoney } from "@/lib/decimal";
import type { CurrencyCode } from "@/lib/format";

export type SalesGrouping = "sale" | "year" | "ticker";

export type SalesTotal = {
  count: number;
  /** Valor líquido: já sem os custos da venda. */
  proceeds: string;
  cost: string;
  profit: string;
  /** Resultado sobre o custo; `null` sem custo ou com custo a informar (seria enganoso). */
  pct: string | null;
  pending: boolean;
};

export type SalesGroup = SalesTotal & {
  label: string;
  /** Custos de negociação do ano (compras e vendas); `null` fora da visão por ano. */
  fees: string | null;
};

/** Moedas com venda ou custo lançado, reais primeiro. */
export function salesCurrencies(sales: Sale[], costs: YearCosts[]): CurrencyCode[] {
  const found = new Set([...sales, ...costs].map((item) => item.currency));
  return (["BRL", "USD"] as const).filter((currency) => found.has(currency));
}

/** Soma vendas de uma moeda só. */
export function salesTotal(sales: Sale[]): SalesTotal {
  const cost = sumMoney(sales.map((sale) => sale.cost_basis));
  const profit = sumMoney(sales.map((sale) => sale.profit));
  const pending = sales.some((sale) => sale.cost_pending);
  return {
    count: sales.length,
    proceeds: sumMoney(sales.map((sale) => sale.proceeds)),
    cost,
    profit,
    pct: pending ? null : percentOf(profit, cost, 2),
    pending,
  };
}

/** Do ano mais recente ao mais antigo; o ano que só teve custos (de compras) também entra. */
export function salesByYear(sales: Sale[], costs: YearCosts[]): SalesGroup[] {
  const yearOf = (sale: Sale) => sale.trade_date.slice(0, 4);
  const years = new Set([...sales.map(yearOf), ...costs.map((item) => String(item.year))]);
  return [...years]
    .sort((a, b) => b.localeCompare(a))
    .map((year) => ({
      label: year,
      ...salesTotal(sales.filter((sale) => yearOf(sale) === year)),
      fees: sumMoney(costs.filter((item) => String(item.year) === year).map((i) => i.amount)),
    }));
}

/** Em ordem alfabética do código. */
export function salesByTicker(sales: Sale[]): SalesGroup[] {
  return [...new Set(sales.map((sale) => sale.ticker))]
    .sort((a, b) => a.localeCompare(b))
    .map((ticker) => ({
      label: ticker,
      ...salesTotal(sales.filter((sale) => sale.ticker === ticker)),
      fees: null,
    }));
}
