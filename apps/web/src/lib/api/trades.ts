/** Compras e vendas, conferências, direitos, eventos da B3 e motivos de compra. */
import type { CurrencyCode } from "../format";
import { postJson, request } from "./client";

// --- Lançamentos -----------------------------------------------------------------

export type TradeSide = "buy" | "sell";

export type TradeItem = {
  id: string;
  trade_date: string;
  ticker: string;
  side: TradeSide;
  quantity: string;
  unit_price: string;
  fees: string;
  /** Compra: o que saiu (com custos). Venda: o que entrou (líquido). */
  total: string;
  currency: CurrencyCode;
  source: "manual" | "import";
  import_id: string | null;
  import_file_name: string | null;
  created_at: string;
  /** Linha do arquivo corrigida pela pessoa (continua do arquivo; reimportar não desfaz). */
  edited_at: string | null;
  /** Data da liquidação (extrato de Movimentação), não do pregão: estimativa no imposto. */
  is_settlement_date: boolean;
  /** Corretora ou banco (só para a pessoa se achar); `null` = não informada. */
  institution: string | null;
  /** Venda lançada mesmo maior que a posição, para corrigir depois. */
  accepts_shortfall: boolean;
};

export type TradeInput = {
  trade_date: string;
  ticker: string;
  side: TradeSide;
  quantity: string;
  unit_price: string;
  fees: string;
  currency: CurrencyCode;
  /** Na edição, campo ausente mantém a corretora salva. */
  institution?: string | null;
  /** Grava mesmo com venda maior que a posição (a central cobra o que falta). */
  accept_shortfall?: boolean;
};

export const listTrades = () => request<TradeItem[]>("/trades");

// Central de inconsistências (Posições): o que deixa o preço médio ou o resultado errado.
export type PortfolioIssueKind =
  | "cost_pending"
  | "zero_cost"
  | "ticker_change"
  | "sale_shortfall"
  | "price_outlier"
  | "value_outlier"
  | "round_trip"
  | "loan_return"
  | "income_without_position"
  | "income_quantity_mismatch";
export type PortfolioIssue = {
  kind: PortfolioIssueKind;
  ticker: string;
  /** Troca de código: o código antigo, com a mesma quantidade. */
  other: string | null;
  /** Preço fora da curva: a negociação, o preço lançado, o fechamento do dia e a diferença em %.
   * Valor fora do padrão: o total (`price`), o valor do meio das outras (`close`) e a `quantity`. */
  trade_id: string | null;
  trade_date: string | null;
  price: string | null;
  currency: CurrencyCode | null;
  close: string | null;
  deviation: string | null;
  /** Avisos de provento (ADR 0023): o provento, as datas, a quantidade gravada e a da carteira.
   * Venda maior que a posição: `quantity` é a vendida e `held`, a que havia para vender. */
  income_id: string | null;
  pay_date: string | null;
  ex_date: string | null;
  quantity: string | null;
  held: string | null;
  /** Saiu e voltou (`round_trip`): a compra que devolve a venda (`trade_id`) e o dia dela. */
  other_id?: string | null;
  back_on?: string | null;
  /** Volta de empréstimo (`loan_return`): quando as ações saíram sem preço no extrato. */
  out_on?: string | null;
  /** Aviso que se pode confirmar ("está certo"): vai de volta em `confirmIssue`. */
  fingerprint?: string | null;
};
export type PortfolioIssues = {
  items: PortfolioIssue[];
  prices_checked: boolean;
  /** Avisos confirmados pela pessoa e escondidos até o lançamento mudar. */
  confirmed?: number;
};
/** Com `quotes`, compara os preços com os fechamentos (só os códigos saem). */
/** Direitos e recibos de subscrição (ADR 0030): fora da carteira, só a posição. */
export type RightsMoveKind =
  "received" | "bought" | "sold" | "exercised" | "lapsed" | "receipt" | "converted";
export type RightsMove = {
  day: string;
  kind: RightsMoveKind;
  quantity: string;
  unit_price: string | null;
};
export type RightsPosition = {
  ticker: string;
  kind: "right" | "receipt";
  main_ticker: string | null;
  quantity: string;
  received: string;
  exercised: string;
  lapsed: string;
  converted: string;
  converted_on: string | null;
  /** Pago em compras de direitos (BRL). */
  bought: string | null;
  /** Recebido nas vendas com preço (BRL). */
  sold: string | null;
  sold_without_price: boolean;
  moves: RightsMove[];
};
export const listRights = () => request<RightsPosition[]>("/portfolio/rights");
export const getPortfolioIssues = (quotes: boolean) =>
  request<PortfolioIssues>(`/portfolio/issues${quotes ? "?quotes=true" : ""}`);
/** "Está certo assim": o aviso some até a negociação ou o provento mudar. */
export const confirmIssue = (issue: PortfolioIssue) =>
  postJson<void>("/portfolio/issues/confirm", {
    kind: issue.kind,
    ref_id: issue.income_id ?? issue.trade_id,
    fingerprint: issue.fingerprint,
  });
/** Desfaz as confirmações da carteira em uso: os avisos voltam. */
export const clearIssueConfirmations = () =>
  request<void>("/portfolio/issues/confirmations", { method: "DELETE" });
/** Histórico do ativo: o que a carteira considera, em ordem, com a posição depois de cada passo. */
export type AssetHistoryKind =
  "buy" | "sell" | "split" | "reverse_split" | "bonus" | "subscription" | "amortization" | "income";
export type AssetHistoryRow = {
  id: string;
  day: string;
  kind: AssetHistoryKind;
  source: "import" | "manual" | "note" | "auto";
  /** No provento, a quantidade gravada (null quando o provento não tem). */
  quantity: string | null;
  /** Posição depois; no provento, a da carteira na data comparada (`held_on`). */
  held: string;
  currency: CurrencyCode;
  unit_price: string | null;
  amount: string | null;
  fees: string | null;
  average: string | null;
  result: string | null;
  cost_pending: boolean;
  income_kind: string | null;
  held_on: string | null;
  /** Provento de um recibo ou direito ligado (HGLG13 no histórico do HGLG11). */
  code?: string | null;
  /** Negócio de nota de corretagem: os custos da nota são rateados pelo valor de cada operação. */
  note: AssetHistoryNote | null;
  /** A corretora da compra ou venda. */
  institution?: string | null;
};
export type AssetHistoryNote = {
  number: string;
  trade_date: string;
  /** Custos totais da nota (corretagem, emolumentos, taxas). */
  costs: string;
  /** Operações da nota que dividiram esses custos. */
  operations: number;
};
export const getAssetHistory = (ticker: string) =>
  request<AssetHistoryRow[]>(`/portfolio/assets/${encodeURIComponent(ticker)}/history`);
export const createTrade = (input: TradeInput) => postJson<{ id: string }>("/trades", input);
/** Lançamentos por pedido em "definir a corretora em lote" (o limite da API). */
const BROKER_BATCH = 5000;
/** A mesma corretora em vários lançamentos; devolve quantos mudaram. */
export async function setTradesBroker(ids: string[], institution: string): Promise<number> {
  let updated = 0;
  for (let start = 0; start < ids.length; start += BROKER_BATCH) {
    const part = await request<{ updated: number }>("/trades/institution", {
      method: "PUT",
      body: JSON.stringify({ trade_ids: ids.slice(start, start + BROKER_BATCH), institution }),
      headers: { "Content-Type": "application/json" },
    });
    updated += part.updated;
  }
  return updated;
}
export const updateTrade = (id: string, input: TradeInput) =>
  request<{ id: string }>(`/trades/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });
export const deleteTrade = (id: string) =>
  request<void>(`/trades/${encodeURIComponent(id)}`, { method: "DELETE" });

// --- Eventos da B3 ---------------------------------------------------------------

export type CorporateEventKind =
  "split" | "reverse_split" | "bonus" | "subscription" | "amortization";

export type CorporateEventItem = {
  id: string;
  event_date: string;
  ticker: string;
  kind: CorporateEventKind;
  quantity: string;
  currency: CurrencyCode;
  /** Custo por ação; na amortização, a devolução de capital por cota. */
  unit_cost: string | null;
  cost_pending: boolean;
  manual: boolean;
  import_file_name: string | null;
  created_at: string;
};

export type CorporateEventInput = {
  event_date: string;
  ticker: string;
  kind: CorporateEventKind;
  quantity: string;
  currency: CurrencyCode;
  unit_cost?: string | null;
};

export const listCorporateEvents = () => request<CorporateEventItem[]>("/corporate-events");
export const createCorporateEvent = (input: CorporateEventInput) =>
  postJson<{ id: string }>("/corporate-events", input);
export const updateCorporateEvent = (id: string, input: CorporateEventInput) =>
  request<{ id: string }>(`/corporate-events/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });
export const setEventCost = (id: string, unitCost: string | null) =>
  request<void>(`/corporate-events/${encodeURIComponent(id)}/cost`, {
    method: "PUT",
    body: JSON.stringify({ unit_cost: unitCost }),
    headers: { "Content-Type": "application/json" },
  });
/** Evento público que falta na carteira (ADR 0031); nada foi gravado. */
export type MissingEvent = {
  ticker: string;
  ex_date: string;
  kind: "split" | "reverse_split" | "bonus";
  /** O tipo veio da B3; senão, é um palpite pela proporção. */
  sure: boolean;
  currency: CurrencyCode;
  /** Posição na véspera da data-ex. */
  held: string;
  /** Ações inteiras a lançar; no grupamento, a nova quantidade. */
  quantity: string;
  /** A conta com a fração. */
  exact: string;
  /** Valor por ação da bonificação, quando a CVM o publica. */
  unit_cost: string | null;
  /** Comunicado da empresa na CVM. */
  notice_url: string | null;
};

/** Evento já lançado sem custo, com o preço oficial ou o comunicado (ADR 0048). */
export type PendingCost = {
  event_id: string;
  event_date: string;
  ticker: string;
  kind: "bonus" | "subscription";
  quantity: string;
  unit_cost: string | null;
  notice_url: string | null;
};

/** Subscrição com prazo aberto de um ativo da carteira. */
export type OpenOffer = {
  ticker: string;
  com_date: string;
  last_day: string;
  price: string;
  percentage: string;
  held: string;
  rights: string;
  total: string;
};

export type EventSearch = {
  items: MissingEvent[];
  failed: string[];
  skipped: string[];
  official: boolean;
  costs: PendingCost[];
  offers: OpenOffer[];
};

export const searchCorporateEvents = () => request<EventSearch>("/corporate-events/search");

export const deleteCorporateEvent = (id: string) =>
  request<void>(`/corporate-events/${encodeURIComponent(id)}`, { method: "DELETE" });

/** "É empréstimo": tira juntas a venda e a compra; sem venda, só a compra que era a volta. */
export const dropLoan = (saleId: string | null, purchaseId: string) =>
  postJson<void>("/trades/loan", { sale_id: saleId, purchase_id: purchaseId });

// Diário de decisões (nasceu como "Por que comprei", H10): motivo, espera, revisão e resultado.
export type DecisionAction = "buy" | "sell" | "hold";
export type Verdict = "right" | "partly" | "wrong";
export type PurchaseReason = {
  id: string;
  ticker: string;
  bought_on: string;
  reason: string;
  reread_on: string;
  action: DecisionAction;
  /** `waiting`: em espera até `wait_until`; `dropped`: desistiu. */
  state: "done" | "waiting" | "dropped";
  wait_until: string | null;
  exit_rule: string | null;
  verdict: Verdict | null;
  lesson: string | null;
  reviewed_on: string | null;
};
export type NewDecision = Pick<
  PurchaseReason,
  "ticker" | "bought_on" | "reason" | "action" | "exit_rule"
> & { wait_days: number | null };
const reasonUrl = (id: string) => `/purchase-reasons/${encodeURIComponent(id)}`;
export const listPurchaseReasons = () => request<PurchaseReason[]>("/purchase-reasons");
export const addPurchaseReason = (body: NewDecision) =>
  postJson<PurchaseReason>("/purchase-reasons", body);
/** Fim da espera: fez ou desistiu. */
export const decideReason = (id: string, done: boolean) =>
  postJson<PurchaseReason>(`${reasonUrl(id)}/decide`, { done });
export const reviewReason = (id: string, verdict: Verdict, lesson: string | null) =>
  postJson<PurchaseReason>(`${reasonUrl(id)}/review`, { verdict, lesson });
/** "Já reli": o lembrete volta em seis meses. */
export const markReasonReread = (id: string) =>
  request<PurchaseReason>(`${reasonUrl(id)}/reread`, { method: "POST" });
export const deletePurchaseReason = (id: string) =>
  request<void>(reasonUrl(id), { method: "DELETE" });
