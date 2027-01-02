/** Metas, classes, objetivos, aportes, limites, patrimônio e FGTS. */
import type { CurrencyCode } from "../format";
import { jsonRequest, postJson, request } from "./client";
import type { AssetClass, CustomClass, CustomClassRef, Position } from "./portfolio";

/** Metas salvas da pessoa, em reais: patrimônio líquido ou renda passiva por mês. */
export type GoalKind = "net_worth" | "passive_income";
export type Goal = { kind: GoalKind; target: string; target_month: string | null };

/** Objetivo com nome e prazo, em reais. */
/** As premissas de um cenário guardado do simulador (números em texto exato, com ponto). */
export type ScenarioInputs = {
  goal: "amount" | "income";
  start: string;
  monthly: string;
  target: string;
  years: number;
  rate_kind: "yearly" | "cdi" | "ipca";
  low: string;
  base: string;
  high: string;
  inflation: string;
  raise_pct: string;
  fee: string;
  tax: "none" | "letters" | "regressive" | "shares";
  withdraw: string;
  withdraw_year: number | null;
  keep_investing: boolean;
  volatility: string;
  one_offs: { kind: "in" | "out"; year: number; amount: string }[];
};
export type SavedScenario = { id: string; name: string; inputs: ScenarioInputs };

export const listScenarios = () => request<SavedScenario[]>("/simulator-scenarios");
export const createScenario = (name: string, inputs: ScenarioInputs) =>
  postJson<{ id: string }>("/simulator-scenarios", { name, inputs });
export const updateScenario = (id: string, name: string, inputs: ScenarioInputs) =>
  request<void>(`/simulator-scenarios/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify({ name, inputs }),
    headers: { "Content-Type": "application/json" },
  });
export const deleteScenario = (id: string) =>
  request<void>(`/simulator-scenarios/${encodeURIComponent(id)}`, { method: "DELETE" });

export type Objective = {
  id: string;
  name: string;
  target: string;
  /** Valor guardado informado, ou o saldo da caixinha ligada; com conta ligada, vale o dela. */
  saved: string;
  target_month: string | null;
  account_id: string | null;
  holding_id: string | null;
  /** O nome da caixinha ligada. */
  box: string | null;
  /**
   * O número do app que a meta segue: o valor de um ativo, a renda fixa e outros, ou o gasto
   * médio de uma categoria (o alvo é um limite). `null` = guardado, conta ou caixinha.
   */
  follows: "asset" | "fixed_income" | "spending" | null;
  ticker: string | null;
  /** `null` em `spending`: a categoria foi apagada. */
  category_id: string | null;
};
export type ObjectiveInput = Omit<Objective, "id" | "box">;

export const listObjectives = () => request<Objective[]>("/objectives");
export const createObjective = (input: ObjectiveInput) =>
  postJson<{ id: string }>("/objectives", input);
export const updateObjective = (id: string, input: ObjectiveInput) =>
  request<void>(`/objectives/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });
export const deleteObjective = (id: string) =>
  request<void>(`/objectives/${encodeURIComponent(id)}`, { method: "DELETE" });

/** Patrimônio em reais no fim de cada mês (o mês atual vai até hoje). */
export type NetWorthPoint = {
  month: string;
  /** Ações e fundos pelo custo (preço médio), sem cotação. */
  invested: string;
  holdings: string;
  accounts: string;
  /** Negativo = dívida. */
  cards: string;
  total: string;
};
export const getNetWorthHistory = () => request<NetWorthPoint[]>("/net-worth/history");

export const listGoals = () => request<Goal[]>("/goals");
export const setGoal = (kind: GoalKind, target: string, targetMonth: string | null) =>
  request<void>(`/goals/${kind}`, {
    method: "PUT",
    body: JSON.stringify({ target, target_month: targetMonth }),
    headers: { "Content-Type": "application/json" },
  });
export const deleteGoal = (kind: GoalKind) => request<void>(`/goals/${kind}`, { method: "DELETE" });

// --- Classes e metas -------------------------------------------------------------

/** Com `customId`, a classe criada pela pessoa (`assetClass` é a base dela). */
export const setAssetClass = (ticker: string, assetClass: AssetClass, customId?: string | null) =>
  request<{ ticker: string; asset_class: AssetClass }>(`/assets/${encodeURIComponent(ticker)}`, {
    method: "PUT",
    body: JSON.stringify({ asset_class: assetClass, custom_class_id: customId ?? null }),
    headers: { "Content-Type": "application/json" },
  });
export const resetAssetClass = (ticker: string) =>
  request<void>(`/assets/${encodeURIComponent(ticker)}`, { method: "DELETE" });

/** `custom` são as metas das classes criadas, pelo id; somam 100% junto com as fixas. */
export const setTargets = (
  currency: CurrencyCode,
  targets: Partial<Record<AssetClass, string>>,
  custom: Record<string, string> = {},
) =>
  request<void>("/allocation/targets", {
    method: "PUT",
    body: JSON.stringify({ currency, targets, custom_targets: custom }),
    headers: { "Content-Type": "application/json" },
  });

export const createClass = (name: string, currency: CurrencyCode, base: AssetClass) =>
  postJson<CustomClass>("/allocation/classes", { name, currency, base_class: base });
export const renameClass = (id: string, name: string) =>
  request<void>(`/allocation/classes/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify({ name }),
    headers: { "Content-Type": "application/json" },
  });
/** Ativos, investimentos e a meta dela voltam para a classe-base. */
export const deleteClass = (id: string) =>
  request<void>(`/allocation/classes/${encodeURIComponent(id)}`, { method: "DELETE" });

export type AssetGoalKind = "quantity" | "value";
export type MagicBasisKey = "year_average" | "twelve_months" | "last_payment";

/** Uma base de rendimento aplicada à posição de hoje. */
/** Um degrau do número mágico: ter `level` vezes ele (`quantity` cotas). */
export type MagicLevel = {
  level: number;
  quantity: string;
  missing_quantity: string;
  missing_cost: string;
  progress_pct: string;
};

export type MagicBasis = {
  income_per_unit: string;
  magic_number: number | null;
  missing_quantity: string | null;
  missing_cost: string | null;
  /** O que a quantidade de hoje rende por período. */
  income: string;
  progress_pct: string | null;
  /** Quantas cotas por período o rendimento já compra (vezes o número mágico). */
  level: number | null;
  /** Próximo degrau: 1 a 10, depois 15, 20, 25, 50, 100, 150… */
  next_level: MagicLevel | null;
  /** Próximo marco redondo (1–5, 10, 15…), só quando é outro degrau. */
  round_level: MagicLevel | null;
};

export type MagicMonth = {
  month: string;
  income_per_unit: string;
  average_per_unit: string | null;
  magic_number: number | null;
  quantity: string;
};

/** Meta do ativo: `current`, `active` e `missing` na unidade da meta. */
export type AssetGoal = {
  kind: AssetGoalKind;
  steps: { target: string; reached: boolean }[];
  current: string | null;
  active: string | null;
  progress_pct: string | null;
  missing: string | null;
  missing_quantity: string | null;
  missing_cost: string | null;
  done: boolean;
};

export type MagicAsset = {
  ticker: string;
  currency: CurrencyCode;
  asset_class: AssetClass;
  /** A classe criada pela pessoa; a tela preenche com a da posição. */
  custom_class?: Position["custom_class"];
  quantity: string;
  price: string | null;
  price_source: "quote" | "average_cost" | null;
  months_paid: number;
  last_paid_on: string | null;
  bases: Record<MagicBasisKey, MagicBasis | null>;
  months: MagicMonth[];
  goal: AssetGoal | null;
};

export type MagicReport = { quotes_requested: boolean; month: string; assets: MagicAsset[] };

/** Número mágico e metas; com `quotes`, só os códigos saem do computador. */
export const getMagicNumber = (quotes: boolean) =>
  request<MagicReport>(quotes ? "/portfolio/magic-number?quotes=true" : "/portfolio/magic-number");

/** Troca as etapas de um ou vários ativos de uma vez; lista vazia apaga. */
export const setAssetGoals = (tickers: string[], kind: AssetGoalKind, steps: string[]) =>
  request<void>("/portfolio/asset-goals", {
    method: "PUT",
    body: JSON.stringify({ tickers, kind, steps }),
    headers: { "Content-Type": "application/json" },
  });

export const setCeiling = (ticker: string, price: string) =>
  request<{ ticker: string; ceiling_price: string; currency: CurrencyCode }>(
    `/assets/${encodeURIComponent(ticker)}/ceiling`,
    {
      method: "PUT",
      body: JSON.stringify({ price }),
      headers: { "Content-Type": "application/json" },
    },
  );
export const clearCeiling = (ticker: string) =>
  request<void>(`/assets/${encodeURIComponent(ticker)}/ceiling`, { method: "DELETE" });

export const setTickerTargets = (
  currency: CurrencyCode,
  assetClass: AssetClass,
  targets: Partial<Record<string, string>>,
  customId?: string | null,
) =>
  request<void>("/allocation/tickers", {
    method: "PUT",
    body: JSON.stringify({
      currency,
      asset_class: assetClass,
      custom_class_id: customId ?? null,
      targets,
    }),
    headers: { "Content-Type": "application/json" },
  });

export type PlanTicker = {
  ticker: string;
  amount: string;
  current_value: string;
  target_pct: string;
  price: string | null;
  /** Cotas inteiras que cabem no valor (só em reais e com cotação). */
  quantity: string | null;
  /** A nota de 1 a 5 da lista de acompanhamento; ordena, sem mudar o valor. */
  priority?: number | null;
};

export type PlanItem = {
  asset_class: AssetClass;
  /** Classe criada pela pessoa; `asset_class` é a base dela. Ausente ou nula = classe fixa. */
  custom_class?: CustomClassRef | null;
  amount: string;
  current_value: string;
  target_pct: string;
  after_pct: string;
  has_ticker_targets: boolean;
  tickers: PlanTicker[];
  above_ceiling: string[];
  /** Com preço teto e sem cotação agora: ficaram de fora (só com cotações). */
  unpriced: string[];
  /** Já passaram do limite por ativo da pessoa: ficam de fora da divisão da classe. */
  over_asset_limit: string[];
  /** Depois do aporte a classe passa do limite de concentração da pessoa. */
  over_class_limit: boolean;
};

export type ConcentrationLimits = { asset_pct: string | null; class_pct: string | null };

/** Limites de concentração da pessoa (% da carteira por ativo e por classe). */
export const getConcentrationLimits = () => request<ConcentrationLimits>("/allocation/limits");

export const putConcentrationLimits = (limits: ConcentrationLimits) =>
  request<ConcentrationLimits>("/allocation/limits", {
    method: "PUT",
    body: JSON.stringify(limits),
    headers: { "Content-Type": "application/json" },
  });

/** Lembrete de rebalancear: por distância da meta (pontos) e por tempo. */
export type RebalanceReminder = {
  distance_points: string | null;
  every_months: number | null;
  reviewed_on: string | null;
  /** Próxima revisão; nula sem intervalo. */
  next_on: string | null;
};

export const getRebalanceReminder = () => request<RebalanceReminder>("/allocation/rebalance");

export const putRebalanceReminder = (
  input: Pick<RebalanceReminder, "distance_points" | "every_months">,
) =>
  request<RebalanceReminder>("/allocation/rebalance", {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });

export const markRebalanceReviewed = () =>
  request<RebalanceReminder>("/allocation/rebalance/reviewed", { method: "POST" });

/** Meta (%) da carteira em uso no exterior (investimentos em dólar); nula sem meta. */
export type RegionTarget = { exterior_pct: string | null };

export const getRegionTarget = () => request<RegionTarget>("/allocation/region");

export const putRegionTarget = (exteriorPct: string | null) =>
  request<RegionTarget>("/allocation/region", {
    method: "PUT",
    body: JSON.stringify({ exterior_pct: exteriorPct }),
    headers: { "Content-Type": "application/json" },
  });

/** Um mês de aporte: o combinado e o dinheiro novo (entradas menos saídas, reserva fora). */
export type ContributionMonth = {
  /** AAAA-MM */
  month: string;
  planned: string | null;
  done: string;
  stocks: string;
  holdings: string;
};

/**
 * 12 meses por moeda até `until` (AAAA-MM; sem ele, o mês atual), ele por último; dólar só
 * com plano ou movimento. `done` é o "aporte do mês" de todas as telas.
 */
export const getContributionPlan = (until?: string) =>
  request<{ currency: CurrencyCode; months: ContributionMonth[] }[]>(
    `/contribution-plan${until ? `?until=${until}` : ""}`,
  );

/** Combina o aporte mensal a partir deste mês; `null` tira o plano. */
export const putContributionPlan = (currency: CurrencyCode, monthlyAmount: string | null) =>
  request<void>("/contribution-plan", {
    method: "PUT",
    body: JSON.stringify({ currency, monthly_amount: monthlyAmount }),
    headers: { "Content-Type": "application/json" },
  });

/** Plano de aporte: o valor vai no corpo (nunca na URL, que aparece em logs). */
export const planContribution = (currency: CurrencyCode, amount: string, quotes: boolean) =>
  postJson<{
    currency: CurrencyCode;
    amount: string;
    quotes_requested: boolean;
    class_limit_pct: string | null;
    asset_limit_pct: string | null;
    items: PlanItem[];
  }>("/allocation/plan", { currency, amount, quotes });

// --- FGTS (fora do patrimônio) ---------------------------------------------------------

export type FgtsBalance = { id: string; employer: string; on_date: string; balance: string };
export type Fgts = { total: string; balances: FgtsBalance[] };
export const getFgts = () => request<Fgts>("/fgts");
export const saveFgts = (body: Omit<FgtsBalance, "id">) => jsonRequest<void>("/fgts", "PUT", body);
export const deleteFgts = (balanceId: string) =>
  jsonRequest<void>(`/fgts/${encodeURIComponent(balanceId)}`, "DELETE");
