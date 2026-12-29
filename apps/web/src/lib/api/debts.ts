/** Dívidas e faturas de cartão. */
import type { CurrencyCode } from "../format";
import { postJson, request } from "./client";
import type { FinanceTransaction } from "./finance";

// --- Dívidas e financiamentos (ADR 0034) ---------------------------------------------

export type Loan = {
  id: string;
  name: string;
  /** `price`: parcela sempre igual; `sac`: a parcela cai todo mês. */
  method: "price" | "sac";
  amount: string;
  rate_pct: string;
  rate_period: "month" | "year";
  months: number;
  first_due: string;
  /** O saldo que o banco mostra, se a pessoa informou, e o dia dele. */
  balance_informed: string | null;
  balance_on: string | null;
  /** Situação de hoje: as parcelas vencidas contam como pagas. */
  paid: number;
  balance: string;
  interest_paid: string;
  interest_left: string;
  /** Nulos quando a dívida terminou. */
  next_payment: string | null;
  next_due: string | null;
  last_due: string;
  yearly_pct: string;
};

export type LoanInput = Pick<
  Loan,
  "name" | "method" | "amount" | "rate_pct" | "rate_period" | "months" | "first_due" | "balance_on"
> & { balance: string | null };

export type Installment = {
  number: number;
  due: string;
  payment: string;
  interest: string;
  principal: string;
  balance: string;
};

/** Zero meses = quitou. */
export type LoanOutcome = {
  months: number;
  payment: string;
  interest: string;
  interest_saved: string;
};

/** `shorter` mantém a parcela e acaba antes; `lighter` mantém o prazo com parcela menor. */
export type LoanSimulation = { shorter: LoanOutcome; lighter: LoanOutcome };

const loanUrl = (id: string) => `/finance/loans/${encodeURIComponent(id)}`;

export const listLoans = () => request<Loan[]>("/finance/loans");
export const createLoan = (body: LoanInput) => postJson<Loan>("/finance/loans", body);
export const updateLoan = (id: string, body: LoanInput) =>
  request<Loan>(loanUrl(id), {
    method: "PUT",
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
  });
export const deleteLoan = (id: string) => request<void>(loanUrl(id), { method: "DELETE" });
export const listInstallments = (id: string) =>
  request<Installment[]>(`${loanUrl(id)}/installments`);
/** Só calcula: nada é gravado. */
export const simulateLoan = (id: string, extra: string) =>
  postJson<LoanSimulation>(`${loanUrl(id)}/simulate`, { extra });

// --- Cartões (Finanças F2) ---------------------------------------------------------

export type CardInvoice = {
  card_id: string;
  /** AAAA-MM do vencimento. */
  month: string;
  closing: string;
  due: string;
  previous_closing: string;
  currency: CurrencyCode;
  /** O que se deve: compras menos estornos. */
  total: string;
  paid: string;
  status: "open" | "closed" | "paid" | "overdue";
  entries: FinanceTransaction[];
  /** Pagamentos do extrato ainda não ligados ao cartão (confirmar no Resumo). */
  pending_transfers: number;
  /** Limite comprometido hoje (dívida + parcelas que vêm); null sem limite cadastrado. */
  limit: {
    limit: string;
    used: string;
    available: string;
    pct_used: string;
    status: "ok" | "warn" | "over";
  } | null;
  /** Parcelas que ainda vêm (não somam no total). */
  projected: {
    posted_on: string;
    amount: string;
    description: string;
    number: number;
    total: number;
  }[];
  /** O total que a pessoa viu no banco; null se ainda não conferiu. */
  check: InvoiceCheck | null;
};
/** Onde a diferença pode estar: parcela por chegar, fatura vizinha, repetida ou sobrando. */
export type InvoiceHint = {
  kind: "installment" | "neighbor" | "repeated" | "extra";
  description: string;
  amount: string;
  transaction_id: string | null;
};
export type InvoiceCheck = {
  bank_total: string;
  /** Banco menos app; "0.00" quando bate. */
  difference: string;
  hints: InvoiceHint[];
};

/** `total` nulo apaga a conferência. */
export const checkCardInvoice = (cardId: string, month: string, total: string | null) =>
  request<void>(
    `/finance/cards/${encodeURIComponent(cardId)}/invoice/check?month=${encodeURIComponent(month)}`,
    {
      method: "PUT",
      body: JSON.stringify({ total }),
      headers: { "Content-Type": "application/json" },
    },
  );

export const getCardInvoice = (cardId: string, month: string) =>
  request<CardInvoice>(
    `/finance/cards/${encodeURIComponent(cardId)}/invoice?month=${encodeURIComponent(month)}`,
  );
export const payCardInvoice = (
  cardId: string,
  input: { from_account_id: string; amount: string; posted_on: string },
) => postJson<{ id: string }>(`/finance/cards/${encodeURIComponent(cardId)}/payments`, input);
