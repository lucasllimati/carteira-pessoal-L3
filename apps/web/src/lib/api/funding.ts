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
};
export const getFunding = (month: string) =>
  request<Funding>(`/finance/funding?month=${encodeURIComponent(month)}`);
/** Vazia volta à ordem do app. */
export const setPayOrder = (category_ids: string[]) =>
  jsonRequest<void>("/finance/funding/order", "PUT", { category_ids });

export type PaidBy = {
  chosen_id: string | null;
  flows: FundingFlow[];
  options: FinanceTransaction[];
};
export const getPaidBy = (entryId: string) =>
  request<PaidBy>(`/finance/entries/${id(entryId)}/paid-by`);
/** `null` volta para a ordem. */
export const choosePaidBy = (entryId: string, income_id: string | null) =>
  jsonRequest<void>(`/finance/entries/${id(entryId)}/paid-by`, "PUT", {
    income_id,
  });
