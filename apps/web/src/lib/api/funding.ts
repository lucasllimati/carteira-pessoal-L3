/** De onde saiu o dinheiro de cada gasto (ADR 0052). */
import { id, jsonRequest, request } from "./client";
import type { FinanceTransaction } from "./finance";

export type FundingFlow = {
  source: "income" | "taken" | "before";
  /** Em `before`, uma entrada do mês anterior que a pessoa escolheu; senão, `null`. */
  source_id: string | null;
  source_category_id: string | null;
  target: "expense" | "stored" | "left";
  /** Em `left`, um gasto do mês seguinte que esta entrada paga; senão, `null`. */
  target_id: string | null;
  target_category_id: string | null;
  amount: string;
  /** A pessoa escolheu; não foi pela ordem. */
  chosen: boolean;
};
export type Funding = {
  flows: FundingFlow[];
  /** As categorias de renda, na ordem de gastar. */
  order: string[];
  transactions: FinanceTransaction[];
  /** Compras deste mês no cartão que se pagam em faturas de depois. */
  later: string;
  /** O que devolveram dos gastos do mês: fica fora de `flows`, que é só a parte da pessoa. */
  returned: {
    income_id: string;
    expense_id: string;
    /** A do gasto. */
    category_id: string | null;
    amount: string;
  }[];
};
export const getFunding = (month: string) =>
  request<Funding>(`/finance/funding?month=${encodeURIComponent(month)}`);
/** Vazia volta à ordem do app. */
export const setPayOrder = (category_ids: string[]) =>
  jsonRequest<void>("/finance/funding/order", "PUT", { category_ids });

/** Vários gastos de uma renda, ou de um resgate, de uma vez; `remove` só desfaz o que é dela. */
export const attachExpenses = (incomeId: string, add: string[], remove: string[] = []) =>
  jsonRequest<void>(`/finance/incomes/${id(incomeId)}/expenses`, "PUT", { add, remove });

/** Os `options` por tipo, na ordem de mostrar. */
export type SourceGroup = {
  kind: "main" | "profit" | "taken" | "other" | "yield";
  ids: string[];
};

export type PaidBy = {
  chosen_id: string | null;
  flows: FundingFlow[];
  /** As entradas e os resgates que podem ter pago. */
  options: FinanceTransaction[];
  groups: SourceGroup[];
  /** Compra no cartão: o mês (AAAA-MM) em que a fatura vence. */
  invoice: string | null;
};
export const getPaidBy = (entryId: string) =>
  request<PaidBy>(`/finance/entries/${id(entryId)}/paid-by`);
/** `null` volta para a ordem. */
export const choosePaidBy = (entryId: string, income_id: string | null) =>
  jsonRequest<void>(`/finance/entries/${id(entryId)}/paid-by`, "PUT", {
    income_id,
  });

/** O mesmo, para todas as compras de uma fatura. */
export type InvoicePaidBy = {
  /** A mesma em todas as compras; senão, `null`. */
  chosen_id: string | null;
  /** Quantas compras têm escolha. */
  chosen: number;
  purchases: number;
  flows: FundingFlow[];
  options: FinanceTransaction[];
  groups: SourceGroup[];
};
const invoiceUrl = (cardId: string, month: string) =>
  `/finance/cards/${id(cardId)}/invoice/paid-by?month=${encodeURIComponent(month)}`;
export const getInvoicePaidBy = (cardId: string, month: string) =>
  request<InvoicePaidBy>(invoiceUrl(cardId, month));
export const chooseInvoicePaidBy = (cardId: string, month: string, income_id: string | null) =>
  jsonRequest<void>(invoiceUrl(cardId, month), "PUT", { income_id });
