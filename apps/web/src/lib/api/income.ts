/** Proventos. */
import type { CurrencyCode } from "../format";
import type { CodePart } from "../income-groups";
import { postJson, request } from "./client";

// --- Proventos -------------------------------------------------------------------

export type IncomeKind = "dividendo" | "jcp" | "rendimento" | "outro";

export type IncomeSummary = {
  currency: CurrencyCode;
  total: string;
  last_12_months: string;
  monthly_average: string;
  /** Quantos meses fechados entram na média: desde o primeiro provento, de 0 a 12. */
  average_months: number;
  this_month: string;
  previous_month: string;
  /** Pagamento depois de hoje: anunciado ou estimado, ainda não recebido. */
  upcoming: string;
  /** Quanto do recebido é estimativa do anúncio: a data passou e nenhum extrato confirmou. */
  estimated_total: string;
  estimated_12_months: string;
  estimated_this_month: string;
};

/** Um dos próximos 12 meses: real lançado, estimado pela data com, anunciado com a data
 * com por vir (quantidade de hoje) e a referência pelo mesmo mês do último ano. */
export type IncomeOutlookMonth = {
  month: string;
  currency: CurrencyCode;
  recorded: string;
  estimated: string;
  announced: string;
  /** Normal: por ativo, o que já é certo ou, sem isso, o costume (ADR 0057). */
  expected: string;
  /** Pessimista. */
  low: string;
  /** Fora do padrão: não entra nas somas. */
  eventual: string;
  assets: IncomeOutlookAsset[];
};

/** Como a projeção foi feita, por cota: líquido, em cotas de hoje. */
export type IncomeProjectionBasis = {
  basis: "last_year" | "once" | "recent" | "eventual";
  normal: string;
  low: string;
  eventual: string;
  /** Mês (AAAA-MM) em que pagou o menor valor. */
  low_month: string | null;
};
export type IncomeOutlookAsset = {
  ticker: string;
  currency: CurrencyCode;
  quantity: string;
  recorded: string;
  estimated: string;
  announced: string;
  expected: string;
  low: string;
  eventual: string;
  /** A projeção pura, antes de o certo tomar o lugar dela. */
  projected: string;
  projected_low: string;
  per_share: IncomeProjectionBasis | null;
};

/** Um mês fechado: o que se teria projetado na véspera dele e o que caiu. */
export type IncomeCheckedMonth = {
  month: string;
  currency: CurrencyCode;
  projected: string;
  low: string;
  received: string;
  assets: { ticker: string; projected: string; low: string; received: string }[];
};

export type IncomeEventItem = {
  id: string;
  pay_date: string;
  ex_date: string | null;
  ticker: string;
  kind: IncomeKind;
  amount: string;
  quantity: string | null;
  currency: CurrencyCode;
  /** `auto` = estimado: do anúncio da B3 ou, com `per_share`, do histórico do Yahoo. */
  source: "manual" | "import" | "auto";
  /** Só nos estimados: o bruto antes do IR retido; `amount` é o líquido. */
  gross_amount: string | null;
  /** Por cota (ADR 0023 e 0025): o total acompanha a posição na data com. */
  per_share: string | null;
  /** Quanto pagou por cota, líquido e em cotas de hoje; nulo sem as cotas da época. */
  per_unit: string | null;
  /** Provento de ação alugada, repassado por quem a pegou emprestada. */
  reimbursement: boolean;
  import_file_name: string | null;
  created_at: string;
  /** Provento corrigido pela pessoa. */
  edited_at: string | null;
};

/**
 * Proventos estimados a partir dos anúncios públicos da B3, para a carteira em uso. Sai
 * só o código de 4 letras de cada empresa ou fundo.
 */
export const syncAutoIncome = () =>
  request<import("../income-auto").AutoSyncResult>("/income/auto-sync", { method: "POST" });

export type IncomeOverview = {
  summary: IncomeSummary[];
  months: { month: string; currency: CurrencyCode; amount: string }[];
  tickers: {
    ticker: string;
    currency: CurrencyCode;
    last_12_months: string;
    total: string;
    /** % dos proventos de 12 meses sobre o custo atual; null sem posição. */
    /** Os 12 meses fechados pelas cotas de hoje, só o que se repete: base do DY e do YoC. */
    current_12_months: string;
    yield_on_cost: string | null;
    /** Direitos e recibos agrupados (ADR 0029): quanto cada código pagou desde o início. */
    parts?: CodePart[];
    /** Classe do ativo, ou o id da criada pela pessoa; também do já vendido. */
    class_key?: string | null;
  }[];
  /** Os próximos 12 meses. */
  outlook: IncomeOutlookMonth[];
  /** O que ainda falta cair no mês em curso. */
  this_month: IncomeOutlookMonth[];
  checked: IncomeCheckedMonth[];
  events: IncomeEventItem[];
  announced: IncomeAnnounced[];
};

/** 12 meses de proventos em reais contra os 12 anteriores; `_real`, a preços de `last`. */
export type RealGrowth = {
  first: string;
  last: string;
  before: string;
  now: string;
  pct: string;
  before_real: string;
  now_real: string;
  real_pct: string;
};

export const getRealGrowth = () => request<RealGrowth | null>("/income/real-growth");

/** Fundo cujo último rendimento por cota ficou bem abaixo do de costume (mediana). */
export type IncomeCut = {
  ticker: string;
  month: string;
  paid: string;
  usual: string;
  pct: string;
};

export const getIncomeCuts = () => request<{ items: IncomeCut[] }>("/income/cuts");

/** Provento anunciado na B3, guardado na última busca (valor em reais). */
export type IncomeAnnounced = {
  ticker: string;
  kind: IncomeKind;
  com_date: string;
  pay_date: string;
  /** Bruto por ação ou cota. */
  rate: string;
  /** Estimativa pela quantidade de hoje; nulos quando a data com já passou. */
  quantity: string | null;
  amount: string | null;
};

/** O total (`amount`) ou o valor por cota com a data com (`per_share`); nunca os dois. */
export type IncomeInput = {
  pay_date: string;
  ticker: string;
  kind: IncomeKind;
  amount?: string | null;
  per_share?: string | null;
  currency: CurrencyCode;
  ex_date?: string | null;
  quantity?: string | null;
  /** Imposto retido no exterior (só no total em dólar): o bruto = amount + withheld. */
  withheld?: string | null;
  /** Reembolso de ação alugada (só no total em reais). */
  reimbursement?: boolean;
};

export const getIncome = () => request<IncomeOverview>("/income");

export type IncomeCheckItem = {
  ticker: string;
  currency: CurrencyCode;
  /** missing: o Yahoo tem e não há lançamento; extra: lançado sem par; different: valor. */
  status: "missing" | "extra" | "different";
  ex_date: string | null;
  pay_date: string | null;
  quantity: string | null;
  per_share: string | null;
  expected: string | null;
  recorded: string | null;
  /** Em dólar: antes dos 30% retidos nos EUA (`expected` é o líquido). */
  gross: string | null;
  /** O lançado à mão com total fixo que pode virar por cota (ADR 0025). */
  fix_id: string | null;
};

/**
 * A data com que o Yahoo explica para lançamentos reais (do extrato ou à mão) que vieram
 * sem ela: o valor lançado só bate com uma data-ex. `ids` são os lançamentos do mesmo
 * pagamento; a pessoa aceita todos ou nenhum.
 */
export type IncomeDateChange = {
  ids: string[];
  ticker: string;
  currency: CurrencyCode;
  pay_date: string;
  /** A proposta: o último pregão antes da data-ex do Yahoo. */
  com_date: string;
  /** A data-ex do Yahoo (a data com é o dia útil anterior). */
  ex_date: string;
  /** Em carteira na data com. */
  quantity: string;
  per_share: string;
  expected: string;
  /** Em dólar, quando o lançado bate com o líquido dos 30% retidos nos EUA. */
  gross: string | null;
  recorded: string;
};

export type IncomeCheck = {
  start: string;
  items: IncomeCheckItem[];
  dates: IncomeDateChange[];
  checked: string[];
  failed: string[];
  skipped: string[];
  disclaimer: string;
};

/** Os últimos `months` meses (o atual conta) ou, com `start` e `end`, só essas datas. */
export type IncomePeriod = { months: number; start?: string; end?: string };

/** Conferência com o Yahoo (opt-in: só os tickers saem). Só leitura. */
export const checkIncomeWithYahoo = ({ months, start, end }: IncomePeriod) =>
  request<IncomeCheck>(
    `/income/yahoo-check?${new URLSearchParams({ months: String(months), ...(start && end ? { start, end } : {}) })}`,
  );

/** Um lançamento de `dates` com a data com que a pessoa viu: o servidor só grava se for a mesma. */
export type DatedChoice = { id: string; com_date: string };

/** `fix`: os `fix_id` que a pessoa viu e deixou marcados; `dated`, as datas com marcadas (separado). */
export type IncomeHistoryInput = IncomePeriod & {
  add_missing: boolean;
  fix: string[];
  dated?: DatedChoice[];
};
export type IncomeHistoryResult = {
  created: number;
  removed: number;
  corrected: number;
  dated: number;
  failed: string[];
  skipped: string[];
};

/** Grava o que a conferência achou: o que falta vira estimado; o total fixo, por cota. */
export const applyYahooHistory = (body: IncomeHistoryInput) =>
  postJson<IncomeHistoryResult>("/income/yahoo-check", body);

/** Um agrupamento da análise de proventos (tipo, classe ou ativo). */
export type IncomeGroup = {
  key: string;
  currency: CurrencyCode;
  total: string;
  monthly_average: string;
  share_pct: string;
  /** Nulo só na soma das duas moedas ("Tudo"), onde o mesmo mês contaria duas vezes. */
  months_paid: number | null;
  /** Só por ativo: quanto cada código do grupo pagou no período (ADR 0029). */
  parts?: CodePart[];
};

/** Proventos filtrados: totais, média mensal do período, mês a mês e agrupamentos. */
export type IncomeAnalysis = {
  start: string;
  end: string;
  months_count: number;
  totals: { currency: CurrencyCode; total: string; monthly_average: string }[];
  by_month: { month: string; currency: CurrencyCode; amount: string }[];
  by_kind: IncomeGroup[];
  by_class: IncomeGroup[];
  /** `key` vazia = ativos sem setor no cadastro. */
  by_sector: IncomeGroup[];
  by_ticker: IncomeGroup[];
  available_kinds: string[];
  available_classes: string[];
  available_sectors: string[];
  available_tickers: string[];
  /** O período em rendimento normal (`main`) e de subscrição (`subscription`), ADR 0029. */
  by_origin: IncomeGroup[];
  /** Quanto cada código pagou, sem juntar o recibo com o principal. */
  by_code: IncomeGroup[];
  /** Os códigos que têm provento e o principal em que contam (o mesmo, se não agrupado). */
  available_codes: { code: string; main: string }[];
  /** Média móvel de 12 meses de cada mês (sem os meses antes do primeiro provento). */
  rolling_average: { month: string; currency: CurrencyCode; amount: string; months: number }[];
  /** Com `split`: quanto cada grupo pagou em cada mês (só os meses com provento). */
  month_split: { month: string; currency: CurrencyCode; key: string; amount: string }[];
};

/** `query` vem de `analysisQuery` (lib/income-filters.ts). */
export const getIncomeAnalysis = (query: string) =>
  request<IncomeAnalysis>(`/income/analysis?${query}`);
export const createIncome = (input: IncomeInput) => postJson<{ id: string }>("/income", input);
export const updateIncome = (id: string, input: IncomeInput) =>
  request<{ id: string }>(`/income/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });
/** Só a data com de um provento recebido (o extrato da B3 não a traz). */
export const setIncomeExDate = (id: string, exDate: string) =>
  request<void>(`/income/${encodeURIComponent(id)}/ex-date`, {
    method: "PUT",
    body: JSON.stringify({ ex_date: exDate }),
    headers: { "Content-Type": "application/json" },
  });
export const deleteIncome = (id: string) =>
  request<void>(`/income/${encodeURIComponent(id)}`, { method: "DELETE" });
