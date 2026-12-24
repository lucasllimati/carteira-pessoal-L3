/**
 * Lançar mais rápido (plano 2026-12-11, 8.5): "Repetir" um lançamento abre um novo com o
 * mesmo ativo, operação, quantidade, custos, moeda e corretora, a data de hoje e o preço vazio (o
 * formulário sugere o fechamento do dia). `lastBuy` acha a compra para "Repetir última
 * compra".
 */
import type { CurrencyCode } from "./format";
import type { TradeItem, TradeSide } from "./api";

export type TradeFields = {
  trade_date: string;
  ticker: string;
  side: TradeSide;
  quantity: string;
  unit_price: string;
  fees: string;
  currency: CurrencyCode;
  institution: string;
};

const field = (value: string) => value.replace(".", ",");

export function repeatValues(trade: TradeItem, today: string): TradeFields {
  return {
    trade_date: today,
    ticker: trade.ticker,
    side: trade.side,
    quantity: field(trade.quantity),
    unit_price: "",
    fees: /^0(\.0+)?$/.test(trade.fees) ? "" : field(trade.fees),
    currency: trade.currency,
    institution: trade.institution ?? "",
  };
}

export function lastBuy(trades: TradeItem[]): TradeItem | null {
  let found: TradeItem | null = null;
  for (const trade of trades) {
    if (trade.side !== "buy") continue;
    if (
      found === null ||
      trade.trade_date > found.trade_date ||
      (trade.trade_date === found.trade_date && trade.created_at > found.created_at)
    ) {
      found = trade;
    }
  }
  return found;
}
