import type { IncomeKind, SheetIncome, SheetTrade } from "./api";
import { formatDate, formatMoney, formatPrice, formatQuantity } from "./format";

export type FieldDiff = { label: string; before: string; after: string };

const EMPTY = "vazio";
const KIND_LABEL: Record<IncomeKind, string> = {
  dividendo: "Dividendo",
  jcp: "JCP",
  rendimento: "Rendimento",
  outro: "Outro provento",
};

const side = (value: SheetTrade["side"]) => (value === "buy" ? "Compra" : "Venda");

type Field<T> = [label: string, key: keyof T, format: (item: T) => string];

/** Só os campos que mudaram, prontos para ler. */
function diff<T extends Record<string, string | null>>(
  fields: Field<T>[],
  before: T,
  after: T,
): FieldDiff[] {
  const raw = (value: string | null | undefined) => value?.replace(".", ",") ?? EMPTY;
  return fields
    .filter(([, key]) => before[key] !== after[key])
    .map(([label, key, format]) => {
      const texts = { before: format(before), after: format(after) };
      // Diferença abaixo das casas mostradas: o número inteiro, para não parecer igual.
      return texts.before === texts.after
        ? { label, before: raw(before[key]), after: raw(after[key]) }
        : { label, ...texts };
    });
}

/** O que mudou entre o lançamento salvo e o da planilha. */
export function diffTrade(before: SheetTrade, after: SheetTrade): FieldDiff[] {
  return diff<SheetTrade>(
    [
      ["Data", "trade_date", (t) => formatDate(t.trade_date)],
      ["Ativo", "ticker", (t) => t.ticker],
      ["Operação", "side", (t) => side(t.side)],
      ["Quantidade", "quantity", (t) => formatQuantity(t.quantity)],
      ["Preço", "unit_price", (t) => formatPrice(t.unit_price, t.currency)],
      ["Custos", "fees", (t) => formatMoney(t.fees, t.currency)],
      ["Moeda", "currency", (t) => t.currency],
    ],
    before,
    after,
  );
}

const total = (income: SheetIncome) =>
  income.amount === null
    ? "calculado pela posição na data com"
    : formatMoney(income.amount, income.currency);

/** O que mudou entre o provento salvo e o da planilha. */
export function diffIncome(before: SheetIncome, after: SheetIncome): FieldDiff[] {
  // Nos dois por cota, a quantidade e o total não vêm da planilha.
  const byShare = before.per_share !== null && after.per_share !== null;
  const typed: Field<SheetIncome>[] = byShare
    ? []
    : [
        [
          "Quantidade",
          "quantity",
          (i) => (i.quantity === null ? EMPTY : formatQuantity(i.quantity)),
        ],
        ["Total", "amount", total],
      ];
  return diff<SheetIncome>(
    [
      ["Pagamento", "pay_date", (i) => formatDate(i.pay_date)],
      ["Data com", "ex_date", (i) => (i.ex_date === null ? EMPTY : formatDate(i.ex_date))],
      ["Ativo", "ticker", (i) => i.ticker],
      ["Tipo", "kind", (i) => KIND_LABEL[i.kind]],
      [
        "Por cota",
        "per_share",
        (i) => (i.per_share === null ? EMPTY : formatPrice(i.per_share, i.currency)),
      ],
      ...typed,
      ["Moeda", "currency", (i) => i.currency],
    ],
    before,
    after,
  );
}

/** "Rendimento de R$ 1,10 por cota, pago em 12/02/2021". */
export function describeIncome(income: SheetIncome): string {
  const value =
    income.per_share === null
      ? total(income)
      : `${formatPrice(income.per_share, income.currency)} por cota`;
  return `${KIND_LABEL[income.kind]} de ${value}, pago em ${formatDate(income.pay_date)}`;
}

/** "Compra de 10 a R$ 150,25 em 10/03/2020". */
export function describeTrade(trade: SheetTrade): string {
  return (
    `${side(trade.side)} de ${formatQuantity(trade.quantity)} a ` +
    `${formatPrice(trade.unit_price, trade.currency)} em ${formatDate(trade.trade_date)}`
  );
}
