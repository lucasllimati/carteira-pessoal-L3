/** Carteiras, posições, vendas e classes. */
import type { CurrencyCode } from "../format";
import { postJson, request } from "./client";
import type { Holding } from "./holdings";

export type Position = {
  ticker: string;
  /** Nome público ("Itaúsa"), que vem com a cotação; sem cotação, nulo. */
  name?: string | null;
  quantity: string;
  average_cost: string;
  total_cost: string;
  currency: CurrencyCode;
  market_price: string | null;
  market_value: string | null;
  unrealized_profit: string | null;
  unrealized_pct: string | null;
  day_change_pct: string | null;
  /** (cotação − preço médio) ÷ preço médio × 100: negativo = abaixo do PM. */
  price_vs_average_pct: string | null;
  quote_as_of: string | null;
  /** % do ativo na carteira inteira da moeda (bolsa, renda fixa e outros, sem a reserva). */
  weight_pct: string;
  /** Classe escolhida pela pessoa ou sugerida pelo código. */
  asset_class: AssetClass;
  /** Classe criada pela pessoa; `asset_class` é a base dela. Ausente ou nula = classe fixa. */
  custom_class?: CustomClassRef | null;
  /** Corretoras em que o ativo está, pelas negociações que a informam. */
  brokers?: string[];
  /** Quanto do ativo está em cada corretora, em % (`broker` nulo = não informada). */
  broker_split?: { broker: string | null; pct: string }[];
  /** Bonificação ou subscrição sem custo informado: o preço médio está incompleto. */
  cost_pending: boolean;
  /** Proventos recebidos do ativo (todo o histórico). */
  income_received: string;
  /** Valor de mercado − valor aplicado + proventos (só com cotação). */
  total_return: string | null;
  total_return_pct: string | null;
  /** Quanto o valor da posição mudou desde o fechamento anterior. */
  day_change: string | null;
  ceiling_price: string | null;
  /** (teto − cotação) ÷ teto × 100: positivo = abaixo do teto. */
  ceiling_gap_pct: string | null;
  /** Sugestão pelo método Bazin (proventos por ação de 12 meses ÷ 6%). */
  bazin_ceiling: string | null;
  /** Proventos recorrentes por cota em 12 meses: a base da sugestão, para refazer com outra taxa. */
  recurring_per_share: string | null;
  /** Meses seguidos com o ativo, até 12. */
  months_held: number | null;
  /** % do ativo no valor das posições da classe. */
  class_weight_pct: string;
  /** Meta do ativo dentro da classe. */
  target_pct: string | null;
  /** Quanto falta (+) ou sobra (−) para a meta do ativo. */
  target_gap: string | null;
};

export type Sale = {
  trade_date: string;
  ticker: string;
  quantity: string;
  proceeds: string;
  cost_basis: string;
  profit: string;
  currency: CurrencyCode;
  /** O custo baixado inclui ações de bonificação ou subscrição com custo a informar. */
  cost_pending: boolean;
  /** Parte casada com compra do mesmo dia (day trade): fora do preço médio. */
  day_trade?: boolean;
};

/** O custo de uma posição em dólar nas duas moedas (cada compra pela PTAX do dia). */
export type DollarCost = {
  ticker: string;
  cost_usd: string;
  cost_brl: string;
  /** Falta o custo de um evento: os números estão incompletos. */
  cost_pending: boolean;
};
export const getDollarCosts = () =>
  request<{ items: DollarCost[]; unavailable: string | null }>("/portfolio/dollar-cost");

/** Uma venda contra ter ficado com as ações (`/portfolio/unsold`). */
export type UnsoldSale = {
  trade_date: string;
  ticker: string;
  currency: CurrencyCode;
  quantity: string;
  proceeds: string;
  /** Com os desdobramentos depois da venda. */
  quantity_now: string;
  value_now: string;
  /** Proventos com data-ex depois da venda, brutos. */
  income: string;
  /** Positivo: ter ficado renderia mais. */
  difference: string;
};
export type UnsoldReport = { items: UnsoldSale[]; missing: string[]; left_out: number };

/** Envia só os códigos ao provedor de cotações; chamar só pelo clique. */
export const getUnsold = () => request<UnsoldReport>("/portfolio/unsold");

export type CurrencySummary = {
  currency: CurrencyCode;
  total_cost: string;
  realized_profit: string;
  market_value: string | null;
  unrealized_profit: string | null;
  positions_without_quote: number;
  /** Valor de mercado quando há cotação, senão o custo. */
  current_value: string;
  /** Renda fixa e outros fora da reserva de emergência. */
  holdings_value: string;
  /** Patrimônio: posições + renda fixa e outros (sem a reserva). */
  net_worth: string;
  /** Proventos recebidos na moeda (todo o histórico). */
  income_received: string;
  /** Resultado das posições com cotação somando os proventos de cada ativo. */
  total_return: string | null;
  total_return_pct: string | null;
};

export type LineError = { line: number; message: string };

export type AssetClass =
  | "acoes"
  | "fiis"
  | "etfs"
  | "bdrs"
  | "stocks"
  | "etfs_exterior"
  | "reits"
  | "renda_fixa"
  | "tesouro"
  | "fundos"
  | "cripto"
  | "caixa"
  | "outros";

export type CustomClassRef = { id: string; name: string };
/** Classe criada pela pessoa (ADR 0035): `base_class` manda no imposto. */
export type CustomClass = CustomClassRef & { currency: CurrencyCode; base_class: AssetClass };

/** Total de uma classe dentro do patrimônio de uma moeda, com a meta (se houver). */
export type ClassSlice = {
  currency: CurrencyCode;
  asset_class: AssetClass;
  /** Classe criada pela pessoa; `asset_class` é a base dela. Ausente ou nula = classe fixa. */
  custom_class?: CustomClassRef | null;
  current_value: string;
  total_cost: string;
  weight_pct: string;
  target_pct: string | null;
  positions: number;
  /** Quanto falta (+) ou sobra (−) para a meta da classe, no valor de hoje. */
  target_gap: string | null;
};

/** Meta de um ativo dentro da sua classe (as de uma classe somam 100%). */
export type TickerTarget = {
  currency: CurrencyCode;
  asset_class: AssetClass;
  /** Classe criada pela pessoa; `asset_class` é a base dela. Ausente ou nula = classe fixa. */
  custom_class?: CustomClassRef | null;
  ticker: string;
  target_pct: string;
};

export type Portfolio = {
  source: "ledger" | "template_csv" | "b3_negociacao";
  trades_read: number;
  quotes_requested: boolean;
  errors: LineError[];
  summary: CurrencySummary[];
  positions: Position[];
  realized: Sale[];
  classes: ClassSlice[];
  /** Investimentos acompanhados pelo valor (inclusive os da reserva). */
  holdings: Holding[];
  ticker_targets: TickerTarget[];
  /** Todas as classes criadas pela pessoa, mesmo sem ativo. */
  custom_classes?: CustomClass[];
  /** Custos lançados de compras e vendas, por ano (o mais recente primeiro). */
  trading_costs: YearCosts[];
};

export type YearCosts = { year: number; currency: CurrencyCode; amount: string };

export const getPortfolio = (quotes: boolean) =>
  request<Portfolio>(quotes ? "/portfolio?quotes=true" : "/portfolio");

// --- Carteiras (ADR 0009) ------------------------------------------------------

/** Uma carteira da pessoa; a principal é a do imposto e da reserva. */
export type PortfolioInfo = {
  id: string;
  name: string;
  is_main: boolean;
  /** Ativos distintos com negócio ou evento. */
  assets: number;
  created_at: string;
};

export const listPortfolios = () => request<PortfolioInfo[]>("/portfolios");
export const createPortfolio = (name: string) => postJson<PortfolioInfo>("/portfolios", { name });
export const renamePortfolio = (id: string, name: string) =>
  request<PortfolioInfo>(`/portfolios/${encodeURIComponent(id)}`, {
    method: "PATCH",
    body: JSON.stringify({ name }),
    headers: { "Content-Type": "application/json" },
  });
/** Torna a principal: o imposto passa a ser calculado nela. */
export const makeMainPortfolio = (id: string) =>
  postJson<PortfolioInfo>(`/portfolios/${encodeURIComponent(id)}/main`, {});
/** Apaga a carteira e tudo dela (a principal não pode); pede a senha e, com o 2FA, um código. */
export const deletePortfolio = (id: string, password: string, code?: string) =>
  request<void>(`/portfolios/${encodeURIComponent(id)}`, {
    method: "DELETE",
    body: JSON.stringify({ password, code: code || undefined }),
    headers: { "Content-Type": "application/json" },
  });
