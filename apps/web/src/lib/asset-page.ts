/** Código do ativo lido da URL da tela do ativo (`/ativo?codigo=`). */
import type { Sale } from "./api";
import { sumMoney } from "./decimal";
import type { CurrencyCode } from "./format";

const CODE = /^[A-Z0-9][A-Z0-9.-]{0,11}$/; // como a API: começa com letra ou número

/** Maiúsculo e sem espaços; `null` quando falta ou não parece um código (a tela explica). */
export function readAssetCode(value: string | null): string | null {
  const code = (value ?? "").trim().toUpperCase();
  return CODE.test(code) ? code : null;
}

/**
 * Anterior e próximo entre as posições abertas, em ordem alfabética (a mesma em qualquer
 * tela). Ativo fora da lista (já vendido) não tem vizinhos.
 */
export function neighbours(
  tickers: string[],
  code: string,
): { previous: string | null; next: string | null } {
  const sorted = [...new Set(tickers)].sort((a, b) => a.localeCompare(b));
  const index = sorted.indexOf(code);
  if (index === -1) return { previous: null, next: null };
  return {
    previous: index > 0 ? sorted[index - 1] : null,
    next: index < sorted.length - 1 ? sorted[index + 1] : null,
  };
}

/** Resumo das vendas de um ativo já vendido; null sem vendas. */
export function soldSummary(sales: Sale[]): {
  profit: string;
  proceeds: string;
  count: number;
  last: string;
  currency: CurrencyCode;
} | null {
  if (sales.length === 0) return null;
  return {
    profit: sumMoney(sales.map((sale) => sale.profit)),
    proceeds: sumMoney(sales.map((sale) => sale.proceeds)),
    count: sales.length,
    last: sales
      .map((sale) => sale.trade_date)
      .sort()
      .at(-1)!,
    currency: sales[0].currency,
  };
}
