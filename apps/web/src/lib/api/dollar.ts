/** Conta em dólar: conversões, saldo, custos e a linha do tempo (`/dollar-account`). */
import { id, jsonRequest, postJson, request } from "./client";
import type { FinanceTransaction } from "./finance";

export type ConversionInput = {
  converted_on: string;
  /** `buy`: reais viram dólares. `sell`: a volta. */
  side: "buy" | "sell";
  /** Tudo o que saiu do banco, com IOF e taxa; na volta, o que chegou nele. */
  brl: string;
  usd: string;
  iof: string;
  fee: string;
  institution: string | null;
};

export type Conversion = ConversionInput & {
  id: string;
  entry_id: string | null;
  /** Reais por dólar, com tudo incluído. */
  paid_rate: string;
  /** PTAX de venda do dia; nulo sem o Banco Central. */
  official_rate: string | null;
  /** Quanto custou a mais que o oficial (negativo: saiu melhor). */
  cost: string | null;
  /** O que sobra do custo sem IOF e taxa: o câmbio da corretora. */
  spread: string | null;
};

/** Tudo acumulado até o dia. */
export type DollarPoint = {
  date: string;
  official: string | null;
  put_usd: string;
  put_brl: string;
  worth_usd: string;
  worth_brl: string | null;
  iof: string;
  fee: string;
  spread: string | null;
  withheld: string | null;
  tax: string | null;
};

export type DollarResult = {
  put_in: string;
  worth: string;
  total: string;
  asset: string;
  dollar: string;
  costs: string;
};

export type DollarAccount = {
  conversions: Conversion[];
  balance_usd: string;
  /** Quanto o saldo já ficou abaixo de zero: faltam conversões. */
  missing_usd: string;
  invested_usd: string;
  without_price: number;
  income_usd: string;
  withheld_brl: string | null;
  tax_brl: string | null;
  rate: string | null;
  rate_date: string | null;
  result: DollarResult | null;
  /** Tem investimento em dólar acompanhado pelo valor, que esta conta não lê. */
  other_dollars: boolean;
  quotes_requested: boolean;
  points: DollarPoint[];
};

export const getDollarAccount = (quotes: boolean) =>
  request<DollarAccount>(`/dollar-account${quotes ? "?quotes=true" : ""}`);
export const createConversion = (body: ConversionInput) =>
  postJson<{ id: string }>("/dollar-account/conversions", body);
export const updateConversion = (key: string, body: ConversionInput) =>
  jsonRequest<void>(`/dollar-account/conversions/${id(key)}`, "PUT", body);
export const deleteConversion = (key: string) =>
  jsonRequest<void>(`/dollar-account/conversions/${id(key)}`, "DELETE");
/** Lançamentos do banco com o valor exato da conversão. */
export const getConversionEntries = (key: string) =>
  request<FinanceTransaction[]>(`/dollar-account/conversions/${id(key)}/entries`);
export const linkConversion = (key: string, entry: string) =>
  jsonRequest<void>(`/dollar-account/conversions/${id(key)}/entry`, "PUT", { entry_id: entry });
export const unlinkConversion = (key: string) =>
  jsonRequest<void>(`/dollar-account/conversions/${id(key)}/entry`, "DELETE");
