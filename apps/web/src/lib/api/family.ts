/** Acesso da família e relatórios. */
import type { CurrencyCode } from "../format";
import { postJson, request } from "./client";
import type { Holding } from "./holdings";
import type { IncomeEventItem, IncomeOverview, IncomeSummary } from "./income";
import type { GoalKind } from "./planning";
import type { AssetClass, CurrencySummary, Position } from "./portfolio";

// Visão da família (ADR 0018): acesso só de leitura entre contas.
export type Given = {
  id: string;
  portfolio_id: string;
  portfolio_name: string;
  email: string;
  allow_quotes: boolean;
  /** Vê também os totais do mês em Finanças. */
  allow_finance: boolean;
  allow_report: boolean;
  created_at: string;
  last_viewed_at: string | null;
};
export type Received = {
  id: string;
  portfolio_name: string;
  owner_email: string;
  /** O dono deixou ver com cotações. */
  allow_quotes: boolean;
  /** O dono deixou ver os totais do mês em Finanças. */
  allow_finance: boolean;
  /** O dono deixou ver o relatório do mês. */
  allow_report: boolean;
  created_at: string;
};
export type SharedView = {
  portfolio_name: string;
  owner_email: string;
  quotes_allowed: boolean;
  /** Só os campos que a visão mostra: vendas, instituição e metas não saem. */
  portfolio: {
    quotes_requested: boolean;
    summary: Pick<
      CurrencySummary,
      | "currency"
      | "total_cost"
      | "market_value"
      | "unrealized_profit"
      | "current_value"
      | "holdings_value"
      | "net_worth"
      | "income_received"
    >[];
    positions: Pick<
      Position,
      | "ticker"
      | "name"
      | "asset_class"
      | "currency"
      | "quantity"
      | "average_cost"
      | "total_cost"
      | "market_price"
      | "market_value"
      | "weight_pct"
      | "income_received"
      | "quote_as_of"
    >[];
    holdings: Pick<
      Holding,
      | "id"
      | "name"
      | "asset_class"
      | "currency"
      | "is_emergency_reserve"
      | "current_value"
      | "as_of"
      | "closed"
    >[];
  };
  income: {
    summary: Pick<
      IncomeSummary,
      | "currency"
      | "total"
      | "last_12_months"
      | "monthly_average"
      | "average_months"
      | "estimated_12_months"
    >[];
    months: IncomeOverview["months"];
    events: Pick<
      IncomeEventItem,
      "id" | "pay_date" | "ticker" | "kind" | "amount" | "currency" | "source"
    >[];
  };
};

export const getShares = () => request<{ given: Given[]; received: Received[] }>("/shares");
/** Dar acesso pede a senha de novo e, com o 2FA ligado, um código. */
export const createShare = (body: {
  portfolio_id: string;
  email: string;
  allow_quotes: boolean;
  allow_finance: boolean;
  allow_report: boolean;
  password: string;
  code?: string;
}) => postJson<{ id: string }>("/shares", body);
/** O dono tira o acesso, ou quem vê sai. */
export const removeShare = (id: string) =>
  request<void>(`/shares/${encodeURIComponent(id)}`, { method: "DELETE" });
/** Cada pedido fica registrado na conta do dono. */
export const getSharedView = (id: string, quotes: boolean) =>
  request<SharedView>(`/shared/${encodeURIComponent(id)}${quotes ? "?quotes=true" : ""}`);

/** Finanças de outra pessoa (ADR 0026): só somas, sem lançamentos nem nomes de contas. */
export type SharedFinance = {
  month: string;
  /** `cards` negativo = a pagar. */
  balances: { currency: CurrencyCode; cash: string; cards: string }[];
  /** O mês, uma linha por moeda. */
  flows: import("../finance").FinanceMonthFlow[];
  /** `name` nulo = sem categoria. */
  categories: {
    name: string | null;
    kind: "expense" | "income";
    currency: CurrencyCode;
    total: string;
  }[];
};
/** Cada pedido fica registrado na conta do dono. */
export const getSharedFinance = (id: string, month: string) =>
  request<SharedFinance>(`/shared/${encodeURIComponent(id)}/finance?month=${month}`);

// Relatório do mês para a família (ADR 0047): só somas, em reais.
export type ReportWorth = {
  month: string;
  /** `stocks` + `holdings`. */
  investments: string;
  /** Bolsa, pelo custo. */
  stocks: string;
  /** Renda fixa e outros, pelo último saldo. */
  holdings: string;
  /** Nulos sem a permissão de Finanças. */
  accounts: string | null;
  cards: string | null;
  total: string;
};
/** Um mês da evolução; `earned` e `spent` nulos sem a permissão de Finanças. */
export type ReportMonth = {
  month: string;
  worth: string | null;
  income: string;
  earned: string | null;
  spent: string | null;
};
export type FamilyReport = {
  month: string;
  /** Nulos no relatório da própria pessoa. */
  portfolio_name: string | null;
  owner_email: string | null;
  worth: ReportWorth | null;
  previous: ReportWorth | null;
  /** Há algo em dólar, que ficou fora do patrimônio. */
  has_dollars: boolean;
  income: { currency: CurrencyCode; amount: string }[];
  /** Média mensal de proventos em reais, hoje. */
  monthly_income: string;
  goals: { kind: GoalKind; target: string; target_month: string | null }[];
  finance: SharedFinance | null;
  /** Até o mês pedido, só dentro dos últimos 12 meses. */
  history: ReportMonth[];
};
/** `shareId` nulo = o da própria pessoa; o de outra fica registrado na conta dela. */
export const getFamilyReport = (shareId: string | null, month: string) =>
  request<FamilyReport>(
    `${shareId === null ? "/family/report" : `/shared/${encodeURIComponent(shareId)}/report`}?month=${month}`,
  );

// Visão consolidada da família (ADR 0021): o que é seu somado ao que compartilharam.
export type FamilyClass = {
  currency: CurrencyCode;
  asset_class: AssetClass;
  current_value: string;
};
export type FamilyPerson = {
  is_self: boolean;
  /** De quem compartilhou; nulo para você. */
  email: string | null;
  portfolios: { name: string; share_id: string | null; quotes_used: boolean }[];
  classes: FamilyClass[];
};
export type FamilyOverview = {
  quotes_requested: boolean;
  people: FamilyPerson[];
  /** Compartilhadas que ficaram fora da soma (teto diário de aberturas). */
  skipped: { share_id: string; portfolio_name: string; owner_email: string; reason: string }[];
};
/** Cada carteira alheia somada fica registrada na conta de quem compartilhou. */
export const getFamilyOverview = (quotes: boolean) =>
  request<FamilyOverview>(`/family/overview${quotes ? "?quotes=true" : ""}`);
