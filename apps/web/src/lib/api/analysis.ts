/** Evolução, rentabilidade, cotações, fundamentos e lista de acompanhamento. */
import type { CurrencyCode } from "../format";
import { request } from "./client";
import type { AssetClass, CustomClassRef } from "./portfolio";

// --- Evolução --------------------------------------------------------------------

export type MonthFlow = {
  /** AAAA-MM */
  month: string;
  currency: CurrencyCode;
  bought: string;
  sold: string;
  invested: string;
};

/** `of`: só os ativos de uma classe. */
export const getHistory = (
  of: { asset_class: AssetClass; custom_class?: { id: string } | null } | null = null,
) => {
  const params = new URLSearchParams();
  if (of) params.set("asset_class", of.asset_class);
  if (of?.custom_class) params.set("custom_class", of.custom_class.id);
  return request<MonthFlow[]>(`/portfolio/history${of ? `?${params.toString()}` : ""}`);
};

// --- Análise: série de valor e lista de acompanhamento ------------------------

export type ValuePoint = {
  date: string;
  invested: string;
  market_value: string;
  /** Proventos recebidos acumulados até a data. */
  income: string;
  /** Ativos sem fechamento na data (entram pelo custo). */
  without_price: number;
  /** Ganho de capital se vendesse tudo na data: mercado menos aplicado. */
  gain: string;
  /** Ganho em % do aplicado (nulo sem aplicado). */
  gain_pct: string | null;
  /** Dinheiro novo acumulado até a data: compras com custos menos o líquido das vendas. */
  contributed: string;
  /** Só com um ativo filtrado: a quantidade na data. */
  quantity?: string | null;
};

export type ValueHistory = {
  currency: CurrencyCode;
  asset_class: AssetClass | null;
  quotes_requested: boolean;
  points: ValuePoint[];
};

/** De onde veio o resultado: ganho de cada ativo no período (`fim - início - dinheiro novo + proventos`). */
export type Contributions = {
  currency: CurrencyCode;
  year: number | null;
  quotes_requested: boolean;
  start: string | null;
  end: string;
  assets: {
    ticker: string;
    asset_class: AssetClass;
    custom_class?: CustomClassRef | null;
    start: string;
    end: string;
    money_in: string;
    income: string;
    gain: string;
    /** Quanto o ganho passou do CDI e do IPCA, em dinheiro; nulo em dólar ou sem o índice. */
    above_cdi?: string | null;
    above_ipca?: string | null;
  }[];
};

/** Ano (de 31/12 do anterior até 31/12 ou hoje), do fim de uma data até hoje ou desde o começo. */
export const getContributions = (
  currency: CurrencyCode,
  period: number | { since: string } | null,
  quotes: boolean,
) => {
  const params = new URLSearchParams({ currency });
  if (typeof period === "number") params.set("year", String(period));
  else if (period !== null) params.set("since", period.since);
  if (quotes) params.set("quotes", "true");
  return request<Contributions>(`/portfolio/contributions?${params.toString()}`);
};

/** O ganho de cada ativo mês a mês; o mês em curso vem por último e vai até hoje. */
export type MonthlyGains = {
  currency: CurrencyCode;
  quotes_requested: boolean;
  months: { month: string; assets: Contributions["assets"] }[];
};

export const getMonthlyGains = (currency: CurrencyCode, months: 12 | 24) =>
  request<MonthlyGains>(
    `/portfolio/monthly-gains?currency=${currency}&months=${months}&quotes=true`,
  );

/** Um ativo numa das datas; `at_cost`: sem preço nela, o valor é o custo. */
export type HoldingOnDay = { quantity: string; value: string; at_cost: boolean };

/** A carteira no fim de `day` ao lado da de hoje. */
export type Snapshot = {
  currency: CurrencyCode;
  quotes_requested: boolean;
  day: string;
  today: string;
  assets: {
    ticker: string;
    asset_class: AssetClass;
    custom_class?: CustomClassRef | null;
    then: HoldingOnDay;
    now: HoldingOnDay;
  }[];
};

export const getSnapshot = (currency: CurrencyCode, day: string, quotes: boolean) => {
  const params = new URLSearchParams({ currency, day });
  if (quotes) params.set("quotes", "true");
  return request<Snapshot>(`/portfolio/snapshot?${params.toString()}`);
};

/** Recalculada do ledger com fechamentos públicos; com `quotes`, só os códigos saem. */
export const getValueHistory = (
  currency: CurrencyCode,
  /** Uma classe: a criada pela pessoa conta separada da base dela. */
  of: { asset_class: AssetClass; custom_class?: CustomClassRef | null } | null,
  quotes: boolean,
  /** Só um ativo (a tela do ativo). */
  ticker?: string,
) => {
  const params = new URLSearchParams({ currency });
  if (of) params.set("asset_class", of.asset_class);
  if (of?.custom_class) params.set("custom_class", of.custom_class.id);
  if (ticker) params.set("ticker", ticker);
  if (quotes) params.set("quotes", "true");
  return request<ValueHistory>(`/portfolio/value-history?${params.toString()}`);
};

/** Índices em base 100 no primeiro ponto (string decimal); `null` sem dado do índice. */
export type ReturnsPoint = {
  date: string;
  portfolio: string;
  /** % abaixo do maior índice até ali (≤ 0). */
  drawdown: string;
  cdi: string | null;
  ipca: string | null;
  ibovespa: string | null;
  /** Dólar em reais (só na carteira em reais). */
  dollar: string | null;
  /** S&P 500 na moeda da carteira. */
  sp500: string | null;
  selic: string | null;
  /** Fundos imobiliários, pela B3. */
  ifix: string | null;
};

export type ReturnsBenchmark =
  "portfolio" | "cdi" | "selic" | "ipca" | "ibovespa" | "ifix" | "dollar" | "sp500";

/** Rentabilidade ponderada no tempo (ADR 0015): aportes e vendas não contam como ganho. */
export type PortfolioReturns = {
  currency: CurrencyCode;
  quotes_requested: boolean;
  /** Carteira inteira em reais: a parte em dólar pela PTAX de venda de cada dia (ADR 0019). */
  combined: boolean;
  /** A série soma a renda fixa e os outros investimentos acompanhados pelo valor (fora a reserva). */
  with_holdings: boolean;
  /** Na carteira inteira, algum dia com dólar ficou sem PTAX: nada sai (`points` vazio). */
  fx_missing: boolean;
  points: ReturnsPoint[];
  /**
   * % de cada mês e de cada ano no histórico inteiro (o CDI ao lado, em real) e o ganho
   * em dinheiro: valorização, vendas e proventos (aporte não conta), com a parte dos proventos.
   */
  months: ({ month: string; portfolio: string; cdi: string | null } & ReturnsGain)[];
  years: ReturnsYear[];
  max_drawdown: string;
  /** % no período (`null` sem dado do índice). */
  totals: Partial<Record<ReturnsBenchmark, string | null>>;
  /** Ganho em dinheiro no período pedido (`null` sem série). */
  period_gain: ReturnsGain | null;
  /** Os ativos pedidos em `compare`, na mesma ordem, com os proventos reinvestidos. */
  assets: ComparedAsset[];
};

/** Um ativo ao lado da carteira: base 100 nos mesmos dias de `points`; `total` `null` = sem dado. */
export type ComparedAsset = {
  code: string;
  values: (string | null)[];
  total: string | null;
  years: { year: number; pct: string }[];
};

/** % do ano da carteira e de cada índice, nos mesmos dias (`null` sem dado do índice). */
export type ReturnsYear = { year: number; portfolio: string; cdi: string | null } & Partial<
  Record<Exclude<ReturnsBenchmark, "portfolio" | "cdi">, string | null>
> &
  ReturnsGain;

/** Ganho em dinheiro (string decimal na moeda da carteira) e a parte dele que veio de proventos. */
export type ReturnsGain = { gain: string; income: string };

/**
 * `since` (AAAA-MM-DD) recomeça o período em 100; com `quotes`, só os códigos saem.
 * `combined` (só em reais): a carteira inteira, com o dólar pela PTAX de cada dia.
 * `fixedIncome`: soma a renda fixa e os outros investimentos (fora a reserva) à bolsa.
 */
export const getReturns = (
  currency: CurrencyCode,
  quotes: boolean,
  since: string | null,
  combined = false,
  fixedIncome = false,
  ticker: string | null = null,
  /** Só uma classe (a criada pela pessoa conta separada da base). */
  of: { asset_class: AssetClass; custom_class?: { id: string } | null } | null = null,
  /** Até 3 ativos para pôr ao lado (só com `quotes`; os códigos saem). */
  compare: string[] = [],
) => {
  const params = new URLSearchParams({ currency });
  if (quotes) for (const code of compare) params.append("compare", code);
  if (of) params.set("asset_class", of.asset_class);
  if (of?.custom_class) params.set("custom_class", of.custom_class.id);
  if (ticker) params.set("ticker", ticker);
  if (quotes) params.set("quotes", "true");
  if (since) params.set("since", since);
  if (combined && currency === "BRL") params.set("combined", "true");
  if (fixedIncome) params.set("fixed_income", "true");
  return request<PortfolioReturns>(`/portfolio/returns?${params.toString()}`);
};

export type CloseSuggestion = {
  ticker: string;
  currency: CurrencyCode;
  date: string;
  /** String decimal; `null` quando não há fechamento até 10 dias antes da data. */
  close: string | null;
  /** O pregão de onde veio o preço (o próprio dia ou o último antes dele). */
  close_date: string | null;
};

/**
 * Fechamento público do ativo na data (sugestão do preço no lançamento manual). Sempre
 * busca no provedor (só o código do ativo sai): chamar só com as cotações ligadas ou
 * depois de um clique da pessoa.
 */
export const getClose = (ticker: string, date: string, currency: CurrencyCode) => {
  const params = new URLSearchParams({ ticker: ticker.trim().toUpperCase(), date, currency });
  return request<CloseSuggestion>(`/market/close?${params.toString()}`);
};

/** Proventos por ação e desdobramentos públicos de um ativo, do mais novo ao mais antigo. */
export type AssetPublicHistory = {
  ticker: string;
  currency: CurrencyCode;
  /** Bruto, por ação da época. */
  dividends: { ex_date: string; per_share: string }[];
  /** Ações novas por ação antiga, como fração (4 e 1: cada ação virou 4). */
  splits: { ex_date: string; numerator: string; denominator: string }[];
  /** Total do ano por ação, em ações de hoje (ajustado por desdobramento). */
  years: { year: number; per_share: string; payments: number }[];
  /** Por ação de hoje, com data-ex nos últimos 12 meses; bruto. */
  last_12_months: string;
};

/** O que o fundo imobiliário declarou à CVM no informe mais recente. */
export type FundReport = {
  ticker: string;
  /** Mês do informe (dia 1º). */
  reference: string;
  /** Valor patrimonial por cota, em reais. */
  book_value: string;
  net_worth: string | null;
  holders: number | null;
  /** `null`: sem imóvel pronto para renda (fundo de papel) ou sem o dado. */
  vacancy: FundVacancy | null;
  /** A do trimestre anterior; `null` sem ela. */
  vacancy_before: FundVacancy | null;
};

export type FundVacancy = {
  reference: string;
  percent: string;
  buildings: number;
  doubtful: boolean;
};

/** `usual_month`: o do informe mais novo da maioria dos fundos; antes dele, atrasou. */
export type FundReports = { items: FundReport[]; usual_month: string | null };

/** Só o código do ativo sai (Yahoo): chame com as cotações ligadas ou num clique. */
export const getAssetPublicHistory = (ticker: string, currency: CurrencyCode) =>
  request<AssetPublicHistory>(
    `/market/asset-history?${new URLSearchParams({ ticker, currency }).toString()}`,
  );

/** Informes dos FIIs na CVM (até 100 códigos). Nenhum código sai do computador da API. */
export const getFundReports = (tickers: string[]) =>
  request<FundReports>(
    `/market/fund-reports?${new URLSearchParams(tickers.map((t) => ["ticker", t])).toString()}`,
  );

/** Lugar entre todos os FIIs do mercado (1 = o maior); `null` sem o dado. */
export type FundPlaces = {
  ticker: string;
  net_worth: { place: number; total: number } | null;
  holders: { place: number; total: number } | null;
};

export const getFundPlaces = (ticker: string) =>
  request<FundPlaces>(`/market/fund-places?ticker=${encodeURIComponent(ticker)}`);

/** Um ativo qualquer, da carteira ou de fora; tudo nulo quando o Yahoo não tem o ativo. */
export type SideAsset = {
  code: string;
  /** Moeda em que é negociado: a do preço e dos proventos por ação. */
  currency: CurrencyCode;
  last_close: string | null;
  last_date: string | null;
  /** Proventos brutos de 12 meses por ação de hoje, e quanto são do último preço. */
  paid_12m: string | null;
  yield_pct: string | null;
  /** Base 100 em cada dia: com os proventos reinvestidos e só o preço. */
  values: (string | null)[];
  price_values: (string | null)[];
  total: string | null;
  price_total: string | null;
  volatility_pct: string | null;
};

export type SideBySide = { currency: CurrencyCode; days: string[]; items: SideAsset[] };

/** Até 10 códigos por pedido. Só os códigos saem (Yahoo): chame com as cotações ligadas. */
export const getSideBySide = (codes: string[], currency: CurrencyCode, years: number) =>
  request<SideBySide>(
    `/market/side-by-side?${new URLSearchParams([
      ...codes.map((code) => ["code", code]),
      ["currency", currency],
      ["years", String(years)],
    ]).toString()}`,
  );

/** Balanço de uma empresa na CVM, por ação (ou por unit). */
export type CompanyReport = {
  ticker: string;
  /** Último dia do período do balanço. */
  reference: string;
  /** Patrimônio por ação; negativo quando a empresa deve mais do que tem. */
  book_value: string;
  /** Lucro de 12 meses por ação; negativo no prejuízo, `null` sem os 12 meses. */
  profit: string | null;
};

/** Balanços das ações (até 100 códigos). Nenhum código sai do computador da API. */
export const getCompanyReports = (tickers: string[]) =>
  request<{ items: CompanyReport[] }>(
    `/market/company-reports?${new URLSearchParams(tickers.map((t) => ["ticker", t])).toString()}`,
  );

/** Um exercício da empresa inteira, em reais (a parte dos sócios). */
export type CompanyYear = { year: number; equity: string; profit: string };
/** Do mais antigo ao mais novo, até cinco; vazio sem balanço na CVM. */
export const getCompanyHistory = (ticker: string) =>
  request<{ ticker: string; years: CompanyYear[] }>(
    `/market/company-history?ticker=${encodeURIComponent(ticker)}`,
  );

/** Um mês do fundo, na cota de hoje (desdobramentos já ajustados). */
export type FundMonth = {
  /** AAAA-MM. */
  month: string;
  book_value: string;
  /** Último fechamento do mês; `null` sem cotações ou sem preço comparável. */
  price: string | null;
  price_to_book: string | null;
  holders: number | null;
};

export type FundHistory = {
  ticker: string;
  quotes_requested: boolean;
  /** Vazio: a CVM não tem o fundo. */
  months: FundMonth[];
  average_price_to_book: string | null;
};

export type FundAverage = {
  ticker: string;
  average_price_to_book: string | null;
  /** Meses com P/VP que entram na média. */
  months: number;
  /** %, sem contar os rendimentos pagos. */
  book_change_12m: string | null;
};

/** P/VP médio de vários FIIs (até 60 códigos); os preços só com `quotes`. */
export const getFundAverages = (tickers: string[], quotes: boolean) =>
  request<{ items: FundAverage[] }>(
    `/market/fund-averages?${new URLSearchParams([
      ...tickers.map((t) => ["ticker", t]),
      ["quotes", String(quotes)],
    ]).toString()}`,
  );

/** Valor patrimonial e P/VP mês a mês; só com `quotes` o código sai (Yahoo), para os preços. */
export const getFundHistory = (ticker: string, quotes: boolean) =>
  request<FundHistory>(
    `/market/fund-history?${new URLSearchParams({ ticker, quotes: String(quotes) }).toString()}`,
  );

export type WatchItem = {
  ticker: string;
  currency: CurrencyCode;
  /** A que a pessoa escolheu ou a sugerida pelo código. */
  asset_class: AssetClass;
  /** A classe criada pela pessoa, quando ela pôs o ativo numa. */
  custom_class?: { id: string; name: string } | null;
  ceiling_price: string | null;
  /** P/VP máximo: abaixo dele, a pessoa é avisada. */
  max_price_to_book: string | null;
  /** Quanto a pessoa quer comprar, de 1 a 5 (5 = o que mais quer). */
  priority: number | null;
  note: string | null;
  market_price: string | null;
  /** De quando é a cotação. */
  quote_as_of: string | null;
  day_change_pct: string | null;
  /** (teto − cotação) ÷ teto × 100: positivo = abaixo do teto. */
  ceiling_gap_pct: string | null;
};

export const getWatchlist = (quotes: boolean) =>
  request<{ quotes_requested: boolean; items: WatchItem[] }>(
    quotes ? "/watchlist?quotes=true" : "/watchlist",
  );

/** Por que uma janela de preço não tem número (a API recusa em vez de chutar). */
export type PriceWindowGap = "no_data" | "short_history" | "few_sessions" | "possible_split";

/** Média, mínima e máxima dos fechamentos dos últimos `days` dias corridos (hoje fora). */
export type PriceWindow = {
  days: number;
  average: string | null;
  low: string | null;
  low_date: string | null;
  high: string | null;
  high_date: string | null;
  sessions: number;
  /** Variação do preço desde o começo da janela, em %. */
  change_pct: string | null;
  unavailable: PriceWindowGap | null;
};

export type AssetPriceRanges = {
  ticker: string;
  windows: PriceWindow[];
  /** Fechamentos de 12 meses, em ordem de data: `pointsOf` corta no período. */
  points: { date: string; close: string }[];
};

export type PriceRanges = {
  currency: CurrencyCode;
  quotes_requested: boolean;
  items: AssetPriceRanges[];
};

/** Variação do preço em `days` dias corridos, até o último fechamento. */
export type PriceChange = {
  days: number;
  change_pct: string | null;
  /** O pregão de onde a conta parte. */
  since: string | null;
  unavailable: PriceWindowGap | null;
};

export type AssetPriceTrend = {
  ticker: string;
  last_close: string;
  last_date: string;
  changes: PriceChange[];
  /** Vazio com um possível desdobramento no período. */
  points: { date: string; close: string }[];
  /** Oscilação do preço em um ano, em %; nula com pouco histórico ou possível desdobramento. */
  volatility_pct: string | null;
};

export type PriceTrends = {
  currency: CurrencyCode;
  quotes_requested: boolean;
  days: number;
  items: AssetPriceTrend[];
};

/** Gráfico pequeno e variações dos ativos abertos. Só com as cotações ligadas. */
export const getPriceTrends = (currency: CurrencyCode, days: 30 | 90 | 365) =>
  request<PriceTrends>(`/portfolio/price-trends?currency=${currency}&days=${days}&quotes=true`);

/** Faixa de preço dos ativos abertos e acompanhados. Só com `quotes`: sem ele vem vazia. */
export const getPriceRanges = (currency: CurrencyCode, quotes: boolean) =>
  request<PriceRanges>(
    `/portfolio/price-ranges?currency=${currency}${quotes ? "&quotes=true" : ""}`,
  );

export const saveWatchItem = (
  ticker: string,
  input: {
    currency: CurrencyCode;
    ceiling_price: string | null;
    max_price_to_book: string | null;
    priority: number | null;
    note: string | null;
  },
) =>
  request<WatchItem>(`/watchlist/${encodeURIComponent(ticker)}`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });

export const removeWatchItem = (ticker: string) =>
  request<void>(`/watchlist/${encodeURIComponent(ticker)}`, { method: "DELETE" });

// --- Mercado: indicadores do dia (lista fixa do servidor) -------------------------

export type MarketIndicator = {
  key: string;
  label: string;
  kind: "currency" | "index" | "commodity" | "crypto";
  /** "R$", "US$" ou "pts". */
  unit: string;
  value: string | null;
  day_change_pct: string | null;
  as_of: string | null;
};

/** Dólar, Ibovespa, S&P 500... Nenhum dado seu sai: a lista é do servidor (com opt-in). */
export const getMarketIndicators = () =>
  request<{ items: MarketIndicator[] }>("/market/indicators");
