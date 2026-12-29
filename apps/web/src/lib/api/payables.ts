/** A pagar: o que a pessoa deve a alguém que comprou por ela. */
import { id, jsonRequest, postJson, request } from "./client";
import type { FinanceTransaction } from "./finance";

export type PayMethod = "pix" | "cash" | "card" | "transfer" | "other";
export type Payable = {
  id: string;
  who: string;
  note: string | null;
  amount: string;
  bought_on: string | null;
  remind_on: string | null;
  paid_on: string | null;
  /** O lançamento que pagou; `null` = pago em dinheiro ou fora do app. */
  payment: FinanceTransaction | null;
  /** Como vai pagar, ou pagou; só informa. */
  method: PayMethod | null;
};
export type Payables = { open: Payable[]; paid: Payable[] };
export type PayableInput = Pick<
  Payable,
  "who" | "note" | "amount" | "bought_on" | "remind_on" | "method"
>;
/** Uma dívida que o lançamento paga: já anotada (`id`) ou nova. */
export type EntryDebt = Pick<Payable, "note" | "amount" | "bought_on"> & {
  id: string | null;
  who: string | null;
};

const url = (payableId: string) => `/finance/payables/${id(payableId)}`;
export const getPayables = () => request<Payables>("/finance/payables");
export const createPayable = (body: PayableInput) =>
  postJson<{ id: string }>("/finance/payables", body);
export const updatePayable = (payableId: string, body: PayableInput) =>
  jsonRequest<void>(url(payableId), "PUT", body);
export const deletePayable = (payableId: string) => jsonRequest<void>(url(payableId), "DELETE");
export const payPayable = (
  payableId: string,
  payment_id: string | null,
  method: PayMethod | null = null,
) => jsonRequest<void>(`${url(payableId)}/paid`, "PUT", { payment_id, method });
export const reopenPayable = (payableId: string) =>
  jsonRequest<void>(`${url(payableId)}/paid`, "DELETE");
/** As saídas que podem ter pago, de qualquer mês. */
export const getPaymentEntries = (amount: string, near: string, search: string) =>
  request<FinanceTransaction[]>(
    `/finance/payables/entries?${new URLSearchParams({ amount, near, search })}`,
  );
