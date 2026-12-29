/** O que mudou num lançamento, em palavras. */
import type { EntryChange } from "./api";
import { type CurrencyCode, formatDate, formatMoney, formatMonthLong } from "./format";

const LABEL: Record<string, string> = {
  account_id: "Conta",
  posted_on: "Data",
  reference_on: "Data de referência",
  amount: "Valor",
  category_id: "Categoria",
  subcategory_id: "Subcategoria",
  own_share: "Sua parte",
  invoice_month: "Fatura",
  tags: "Etiquetas",
};
const SEALED: Record<string, string> = {
  title: "O nome mudou",
  note: "A observação mudou",
  description: "A descrição mudou",
};

const NO_VALUE: Record<string, string> = {
  category_id: "sem categoria",
  subcategory_id: "sem subcategoria",
  own_share: "sem divisão",
  reference_on: "sem data",
  invoice_month: "a do fechamento",
  tags: "nenhuma",
};

export function changeText(change: EntryChange, currency: CurrencyCode, hidden: boolean): string {
  const { field, before, after } = change;
  if (SEALED[field]) return SEALED[field];
  if (field === "reconciled")
    return after === "true" ? "Marcado como conferido" : "Deixou de estar conferido";
  if (field === "transfer_id")
    return after ? "Ligado como transferência" : "Deixou de ser transferência";
  if (field === "is_fixed")
    return after === null
      ? "Gasto fixo: volta a valer o da subcategoria"
      : after === "true"
        ? "Marcado como gasto fixo"
        : "Marcado como gasto variável";
  const show = (value: string | null) => {
    if (!value) return NO_VALUE[field] ?? "vazio";
    if (field === "amount" || field === "own_share") return formatMoney(value, currency, hidden);
    if (field === "posted_on" || field === "reference_on") return formatDate(value);
    if (field === "invoice_month") return formatMonthLong(value.slice(0, 7));
    return value;
  };
  return `${LABEL[field] ?? "Outro campo"}: de ${show(before)} para ${show(after)}`;
}
