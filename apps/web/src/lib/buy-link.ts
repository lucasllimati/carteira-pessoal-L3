/**
 * Link para "Compras e vendas" com o formulário de compra já preenchido: a compra que
 * faltou na importação (só o ativo) e a compra sugerida pelo plano de aporte (ativo,
 * quantidade, preço e moeda). A volta (`buyFromParams`) valida cada campo: nada da URL
 * vai cru para o formulário.
 */
import type { TradeSide } from "./api";
import type { CurrencyCode } from "./format";
import { tickerFromParam } from "./missing-buy";

export type BuyPrefill = {
  ticker: string;
  quantity: string | null;
  unitPrice: string | null;
  currency: CurrencyCode | null;
  /** Lançamento que falta no passado: a operação certa e a data em branco (a pessoa informa). */
  side?: TradeSide;
  date?: "";
};

// Números como a API manda ("12", "10.5"), com as casas que o formulário aceita.
const QUANTITY = /^\d{1,12}(\.\d{1,10})?$/;
const PRICE = /^\d{1,12}(\.\d{1,8})?$/;

function positive(value: string | null, pattern: RegExp): string | null {
  if (value === null || !pattern.test(value)) return null;
  return /^0+(\.0+)?$/.test(value) ? null : value;
}

/** "Registrar aporte do mês": abre Posições já com o plano de aporte aberto; de lá, cada
 * ativo sugerido tem "Lançar" (`buyHref`). */
export const PLAN_HREF = "/carteira?aporte=1";

/** A URL pede o plano de aporte aberto (`PLAN_HREF`)? */
export function opensPlan(search: string): boolean {
  return new URLSearchParams(search).get("aporte") === "1";
}

export function buyHref(buy: {
  ticker: string;
  quantity?: string | null;
  price?: string | null;
  currency?: CurrencyCode | null;
}): string {
  const query = new URLSearchParams({ novo: "1", ativo: buy.ticker });
  if (buy.quantity) query.set("qtd", buy.quantity);
  if (buy.price) query.set("preco", buy.price);
  if (buy.currency) query.set("moeda", buy.currency);
  return `/lancamentos?${query.toString()}`;
}

export function buyFromParams(params: { get(name: string): string | null }): BuyPrefill | null {
  const ticker = tickerFromParam(params.get("ativo"));
  if (ticker === null) return null;
  const currency = params.get("moeda");
  return {
    ticker,
    quantity: positive(params.get("qtd"), QUANTITY),
    unitPrice: positive(params.get("preco"), PRICE),
    currency: currency === "BRL" || currency === "USD" ? currency : null,
  };
}
