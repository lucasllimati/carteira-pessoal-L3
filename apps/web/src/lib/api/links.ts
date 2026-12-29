/** Pagamento de fatura contando como gasto e movimentos do extrato que são de uma caixinha. */
import { id, jsonRequest, request } from "./client";
import type { FinanceTransaction } from "./finance";

export type BillPayment = {
  transaction: FinanceTransaction;
  /** Os cartões que podem ser: os que têm compras no app. */
  card_ids: string[];
  /** O que o app acha que é; `null` = a pessoa escolhe. */
  card_id: string | null;
};
export const listBillPayments = (month: string) =>
  request<BillPayment[]>(`/finance/bill-payments?month=${encodeURIComponent(month)}`);
/** O dinheiro foi para outra conta da pessoa, ou veio dela: vira transferência. */
export const moveToAccount = (transaction: string, account_id: string) =>
  jsonRequest<{ id: string }>(`/finance/moved/${encodeURIComponent(transaction)}`, "PUT", {
    account_id,
  });
export const markBillPayment = (transaction: string, card_id: string) =>
  jsonRequest<{ id: string }>(`/finance/bill-payments/${id(transaction)}`, "PUT", { card_id });

export type BoxMove = {
  transaction: FinanceTransaction;
  /** As caixinhas cujo último saldo é de antes do movimento. */
  box_ids: string[];
  /** A única daquele banco; `null` = a pessoa escolhe. */
  box_id: string | null;
};
export type BoxMoves = { boxes: { id: string; name: string }[]; moves: BoxMove[] };
export const getBoxMoves = () => request<BoxMoves>("/finance/box-moves");
export const applyBoxMove = (transaction: string, box_id: string) =>
  jsonRequest<void>(`/finance/box-moves/${id(transaction)}`, "PUT", { box_id });
