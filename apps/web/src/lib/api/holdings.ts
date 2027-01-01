/** Renda fixa e outros, previdência, reserva, comparador e resgate. */
import type { HoldingIndexer, HoldingTreasury, TaxRegime } from "../fixed-income";
import type { CompareRequest } from "../fixed-income-compare";
import type { CurrencyCode } from "../format";
import { type LegalSource, postJson, request } from "./client";
import type { AssetClass, CustomClassRef } from "./portfolio";

// --- Renda fixa e outros ---------------------------------------------------------

export type HoldingEntryKind = "deposit" | "withdrawal" | "balance" | "close";

export type Holding = {
  id: string;
  name: string;
  asset_class: AssetClass;
  /** Classe criada pela pessoa; `asset_class` é a base dela. Ausente ou nula = classe fixa. */
  custom_class?: CustomClassRef | null;
  currency: CurrencyCode;
  institution: string | null;
  is_emergency_reserve: boolean;
  /** Criado pela importação do extrato da B3. */
  imported: boolean;
  current_value: string;
  deposits: string;
  withdrawals: string;
  yield_amount: string;
  /** Rendimento sobre o total aportado; null sem aportes. */
  yield_pct: string | null;
  /** Data do último saldo informado. */
  as_of: string | null;
  closed: boolean;
  entries: number;
  /** Resgate sem aplicação conhecida (extrato do meio do histórico): rendimento desconhecido. */
  incomplete: boolean;
  /** Vencimento informado pela pessoa. */
  maturity_date: string | null;
  /** Taxa combinada, em texto ("110% do CDI"); o app não calcula com ela. */
  rate_label: string | null;
  /** Indexador para a projeção na curva (ADR 0020). */
  indexer?: HoldingIndexer | null;
  /** Título do Tesouro ligado (o vencimento é `maturity_date`) e quantidade. */
  treasury?: HoldingTreasury | null;
  /** Tributação para o líquido estimado (no Tesouro, a tabela regressiva vale sem informar). */
  tax_regime?: TaxRegime | null;
  /** Previdência privada: o plano e como o resgate é tributado (nulo = ainda não escolheu). */
  pension_plan?: PensionPlan | null;
  pension_regime?: PensionRegime | null;
  /** Estimativa bruta, antes do IR (só na lista e no detalhe de /holdings). */
  projection?: HoldingProjection | null;
  /** Valor de hoje pelo PU de resgate do Tesouro × quantidade (só com cotações ligadas). */
  treasury_quote?: TreasuryQuote | null;
  /** Fundo no informe diário da CVM: CNPJ e quantas cotas. */
  fund?: HoldingFund | null;
  /** Cota publicada × cotas (só com cotações ligadas), antes do IR. */
  fund_quote?: { value: string; quota: string; base_date: string } | null;
  /** Caixinha (ADR 0053): renda fixa com nome e descrição da pessoa. */
  is_box?: boolean;
  description?: string | null;
};

export type HoldingFund = { cnpj: string; quotas: string };

export type PensionPlan = "pgbl" | "vgbl";
export type PensionRegime = "progressive" | "regressive";
export type PensionPlanSummary = {
  id: string;
  name: string;
  plan: PensionPlan;
  regime: PensionRegime | null;
  current_value: string;
  /** Soma dos aportes registrados (o saldo de partida não conta). */
  contributed: string;
  contributed_year: string;
  /** Aportes por alíquota da tabela regressiva; nulo na progressiva ou depois de um resgate. */
  brackets: { pct: string; amount: string }[] | null;
  next_drop: { date: string; pct: string; amount: string } | null;
};
export type Pension = {
  year: number;
  /** Quanto do rendimento tributável o PGBL abate, em % ("12"). */
  deduction_pct: string;
  /** Último dia útil do ano. */
  last_day: string;
  pgbl_year: string;
  plans: PensionPlanSummary[];
  sources: LegalSource[];
  disclaimer: string;
};
export type PensionRoom = { limit: string; contributed: string; room: string; excess: string };
export const getPension = () => request<Pension>("/pension");
/** Quanto do PGBL ainda abate. O rendimento vai no corpo e não é guardado. */
export const getPensionRoom = (taxable_income: string) =>
  postJson<PensionRoom>("/pension/deduction", { taxable_income });

export type HoldingProjection = {
  /** Na curva, hoje. */
  value_today: string | null;
  /** No vencimento, se ainda por vir. */
  at_maturity: string | null;
  /** Taxa anual equivalente pela premissa. */
  annual_pct: string | null;
  /** Resgate total estimado hoje e no vencimento, com a tributação (caso rf-001). */
  net_today?: HoldingNet | null;
  net_at_maturity?: HoldingNet | null;
};

export type HoldingNet = { iof: string; income_tax: string; net: string };

export type TreasuryQuote = {
  value: string;
  unit_price: string;
  rate: string | null;
  base_date: string;
};

/** Premissas da projeção: CDI e Selic médios recentes anualizados e IPCA de 12 meses. */
export type CurvePremises = {
  cdi_annual_pct: string | null;
  cdi_days: number;
  ipca_12m_pct: string | null;
  ipca_until: string | null;
  selic_annual_pct?: string | null;
  selic_days?: number;
};

export type HoldingEntryItem = {
  id: string;
  entry_date: string;
  kind: HoldingEntryKind;
  amount: string;
  imported: boolean;
  created_at: string;
};

export type MonthYield = {
  month: string;
  amount: string;
  /** % do mês (Simple Dietz); null sem saldo informado no mês. */
  pct: string | null;
  known: boolean;
};

/** Rendimento contra o CDI nos mesmos dias (de um saldo informado a outro). */
export type CdiComparison = {
  start: string;
  end: string;
  yield_pct: string;
  cdi_pct: string;
  /** null quando o CDI do período não é positivo. */
  pct_of_cdi: string | null;
};

export type HoldingVsCdi = {
  /** Do penúltimo ao último saldo informado. */
  last: CdiComparison | null;
  /** Períodos que terminam nos últimos 365 dias, encadeados. */
  twelve_months: CdiComparison | null;
};

export type HoldingDetail = {
  holding: Holding;
  entries: HoldingEntryItem[];
  monthly: MonthYield[];
  /** Só em reais, com saldos informados e o CDI disponível. */
  vs_cdi: HoldingVsCdi | null;
  /** Premissas da projeção, quando o indexador usa CDI ou IPCA. */
  premises?: CurvePremises | null;
  /** Curva da taxa desde a aplicação e os valores reais; nula sem indexador. */
  growth?: HoldingGrowth | null;
};

export type RealPoint = {
  day: string;
  value: string;
  source: "balance" | "treasury";
  /** A curva no mesmo dia; nula depois do vencimento. */
  projected: string | null;
  gap: string | null;
  gap_pct: string | null;
};
export type HoldingGrowth = {
  /** Depois deste dia, os pontos são projeção. */
  today: string;
  points: { day: string; value: string }[];
  reals: RealPoint[];
  /** Preço do Tesouro no fim de cada mês, desde a última compra; vazio sem cotações. */
  market: RealPoint[];
};

export type HoldingInput = {
  name: string;
  asset_class: AssetClass;
  /** Classe criada pela pessoa; nula tira. */
  custom_class_id?: string | null;
  currency: CurrencyCode;
  institution: string | null;
  is_emergency_reserve: boolean;
  maturity_date?: string | null;
  rate_label?: string | null;
  indexer?: HoldingIndexer | null;
  treasury?: HoldingTreasury | null;
  tax_regime?: TaxRegime | null;
  pension_plan?: PensionPlan | null;
  pension_regime?: PensionRegime | null;
  fund?: HoldingFund | null;
  /** Ausentes, a edição mantém; descrição vazia apaga. */
  is_box?: boolean;
  description?: string;
  first_entry?: { entry_date: string; kind: "deposit" | "balance"; amount: string } | null;
};

export type HoldingEntryInput = { entry_date: string; kind: HoldingEntryKind; amount: string };

/** Com `quotes`, traz também o preço do Tesouro e a cota dos fundos ligados. */
export const listHoldings = (quotes = false) =>
  request<Holding[]>(`/holdings${quotes ? "?quotes=true" : ""}`);
/** Com `quotes`, o valor do título do Tesouro ligado (o arquivo público inteiro é baixado). */
export const getHolding = (id: string, quotes = false) =>
  request<HoldingDetail>(`/holdings/${encodeURIComponent(id)}${quotes ? "?quotes=true" : ""}`);
export const createHolding = (input: HoldingInput) => postJson<{ id: string }>("/holdings", input);
export const updateHolding = (id: string, input: HoldingInput) =>
  request<void>(`/holdings/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });
export const deleteHolding = (id: string) =>
  request<void>(`/holdings/${encodeURIComponent(id)}`, { method: "DELETE" });
export const addHoldingEntry = (id: string, input: HoldingEntryInput) =>
  postJson<{ id: string }>(`/holdings/${encodeURIComponent(id)}/entries`, input);
/** Resgate total pelo valor que caiu na conta: acerta o saldo do dia e encerra. */
export const redeemHolding = (id: string, input: { on: string; amount: string }) =>
  postJson<void>(`/holdings/${encodeURIComponent(id)}/redeem`, input);
/** Divide uma caixinha em várias; o que não for dividido fica nela. */
export const splitBox = (
  id: string,
  input: { total: string; parts: { name: string; amount: string }[] },
) => postJson<void>(`/holdings/${encodeURIComponent(id)}/split`, input);
export const deleteHoldingEntry = (id: string, entryId: string) =>
  request<void>(`/holdings/${encodeURIComponent(id)}/entries/${encodeURIComponent(entryId)}`, {
    method: "DELETE",
  });

// --- Reserva de emergência -------------------------------------------------------

export type ReserveOverview = {
  currency: CurrencyCode;
  current_value: string;
  deposits: string;
  yield_total: string;
  yield_12_months: string;
  last_known: MonthYield | null;
  monthly: MonthYield[];
  goal: { monthly_cost: string; months: number; target: string } | null;
  months_covered: string | null;
  holdings: number;
  /** Parte da reserva que só vence depois de hoje. */
  locked_value: string;
  /** 12 meses contra o CDI (média ponderada pelo valor) e o de cada investimento. */
  cdi: {
    pct_of_cdi: string | null;
    holdings: { holding_id: string; vs_cdi: HoldingVsCdi }[];
  } | null;
};

export const getReserve = () => request<ReserveOverview[]>("/reserve");
export const setReserveGoal = (currency: CurrencyCode, monthlyCost: string, months: number) =>
  request<void>(`/reserve/goal/${currency}`, {
    method: "PUT",
    body: JSON.stringify({ monthly_cost: monthlyCost, months }),
    headers: { "Content-Type": "application/json" },
  });
export const deleteReserveGoal = (currency: CurrencyCode) =>
  request<void>(`/reserve/goal/${currency}`, { method: "DELETE" });

/** PTAX de venda mais recente (reais por dólar); nulos sem dado ou com a busca desligada. */
export const getPtax = () => request<{ rate: string | null; date: string | null }>("/market/ptax");

/** CDI recente anualizado e IPCA de 12 meses (Banco Central): partida do simulador. */
export const getMarketPremises = () => request<CurvePremises>("/market/premises");

/** Uma opção do comparador de renda fixa (caso rf-002). */
export type FixedIncomeOutcome = {
  gross: string;
  iof: string;
  income_tax: string;
  net: string;
  /** Líquida, ao ano; nula sem dia útil no prazo. */
  net_annual_pct: string | null;
  /** % do CDI de um CDB que deixaria o mesmo líquido; nulo sem o CDI. */
  cdb_cdi_pct: string | null;
};
/** O líquido de cada opção, na ordem pedida, se o resgate fosse em `until`. */
export type FixedIncomeCurvePoint = { until: string; nets: (string | null)[] };
export type FixedIncomeComparison = {
  today: string;
  /** Já no cenário pedido. */
  premises: CurvePremises | null;
  /** Na ordem das opções pedidas; nulo sem o índice da opção. */
  results: (FixedIncomeOutcome | null)[];
  curve: FixedIncomeCurvePoint[];
};
/** Só calcula: nada é gravado e o valor vai no corpo, nunca na URL. */
export const compareFixedIncome = (input: CompareRequest) =>
  postJson<FixedIncomeComparison>("/market/fixed-income/compare", input);

// --- De onde resgatar primeiro (caso rf-003) -----------------------------------------------

export type RedeemPart = { gross: string; iof: string; income_tax: string; net: string };
export type RedeemCandidate = {
  id: string;
  name: string;
  is_emergency_reserve: boolean;
  maturity_date: string | null;
  source: "treasury" | "curve" | "balance";
  total: RedeemPart;
  tax_pct: string;
  next_drop: { day: string; saving: string } | null;
  take: RedeemPart | null;
};
export type RedeemOrder = {
  items: RedeemCandidate[];
  /** Fora da fila: sem a tributação, ou tributado sem saldo informado. */
  unknown: { id: string; name: string; reason: "tax" | "balance" }[];
  missing: string;
};
export const getRedeemOrder = (quotes: boolean, amount?: string) => {
  const query = new URLSearchParams({ quotes: String(quotes) });
  if (amount) query.set("amount", amount);
  return request<RedeemOrder>(`/holdings/redeem-order?${query}`);
};
