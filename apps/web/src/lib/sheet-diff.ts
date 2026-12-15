import type { SheetTrade } from "./api";
import { formatDate, formatMoney, formatPrice, formatQuantity } from "./format";

export type FieldDiff = { label: string; before: string; after: string };

const side = (value: SheetTrade["side"]) => (value === "buy" ? "Compra" : "Venda");

/** Só os campos que mudaram entre o lançamento salvo e o da planilha, prontos para ler. */
export function diffTrade(before: SheetTrade, after: SheetTrade): FieldDiff[] {
  const fields: [string, keyof SheetTrade, (t: SheetTrade) => string][] = [
    ["Data", "trade_date", (t) => formatDate(t.trade_date)],
    ["Ativo", "ticker", (t) => t.ticker],
    ["Operação", "side", (t) => side(t.side)],
    ["Quantidade", "quantity", (t) => formatQuantity(t.quantity)],
    ["Preço", "unit_price", (t) => formatPrice(t.unit_price, t.currency)],
    ["Custos", "fees", (t) => formatMoney(t.fees, t.currency)],
    ["Moeda", "currency", (t) => t.currency],
  ];
  return fields
    .filter(([, key]) => before[key] !== after[key])
    .map(([label, key, format]) => {
      const texts = { before: format(before), after: format(after) };
      // Diferença abaixo das casas mostradas: o número inteiro, para não parecer igual.
      return texts.before === texts.after
        ? { label, before: before[key].replace(".", ","), after: after[key].replace(".", ",") }
        : { label, ...texts };
    });
}

/** "Compra de 10 a R$ 150,25 em 10/03/2020". */
export function describeTrade(trade: SheetTrade): string {
  return (
    `${side(trade.side)} de ${formatQuantity(trade.quantity)} a ` +
    `${formatPrice(trade.unit_price, trade.currency)} em ${formatDate(trade.trade_date)}`
  );
}
