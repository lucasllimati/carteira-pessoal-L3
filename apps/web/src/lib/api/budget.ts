/** Orçamento, previsões, tendências, recorrentes, sugestões e tetos por etiqueta. */
import { id, jsonRequest, postJson, request } from "./client";
import type { IncompleteMonth } from "./finance";

// --- Histórico e calendário (Finanças) ---------------------------------------------

/** Gasto por categoria nos 12 meses até o escolhido, em reais (`category_id` null = sem). */
export type SpendingHistory = {
  months: string[];
  rows: { category_id: string | null; values: string[]; total: string; average: string }[];
};

export const getSpendingHistory = (month: string) =>
  request<SpendingHistory>(`/finance/spending-history?month=${encodeURIComponent(month)}`);

export type SubcategorySpending = { category_id: string; subcategory_id: string; total: string };

/** Gasto por subcategoria no mês, ou de `since` até ele (até 12 meses), do maior para o menor. */
export const getSubcategorySpending = (month: string, since = month) =>
  request<SubcategorySpending[]>(
    `/finance/subcategory-spending?month=${encodeURIComponent(month)}&since=${encodeURIComponent(since)}`,
  );

/** Receitas e gastos de cada dia do mês com movimento, em reais. */
export type DayFlow = { day: string; income: string; expense: string };

export const getMonthDays = (month: string) =>
  request<DayFlow[]>(`/finance/days?month=${encodeURIComponent(month)}`);

/** Médias por mês dos últimos meses fechados contra os mesmos meses do ano anterior. */
export type LifestyleTrend = {
  months: number;
  first: string;
  last: string;
  income_before: string;
  income_now: string;
  expense_before: string;
  expense_now: string;
  verdict: "absorbed" | "saved" | "spending_up" | "income_down" | "spending_down" | "steady";
};

export type CategoryChange = {
  kind: "expense" | "income";
  category_id: string | null;
  now: string;
  before: string;
};

export type PeriodComparison = {
  start: string;
  end: string;
  before_start: string;
  before_end: string;
  /** Da maior diferença para a menor. */
  rows: CategoryChange[];
};

/** Gasto médio por dia da semana (de segunda a domingo) e por dia do mês (1 a 31). */
export type Rhythm = { months: number; weekdays: string[]; days: string[] };

export type FinanceTrends = {
  lifestyle: LifestyleTrend | null;
  month: PeriodComparison;
  year: PeriodComparison;
  rhythm: Rhythm | null;
};

export const getFinanceTrends = (month: string) =>
  request<FinanceTrends>(`/finance/trends?month=${encodeURIComponent(month)}`);

// --- Orçamento (Finanças F3) ------------------------------------------------------

export type BudgetStatus = "ok" | "warn" | "over" | "none";

/** Uma categoria no mês: orçado (null = sem orçamento), gasto, quanto falta e situação. */
export type BudgetLine = {
  category_id: string;
  budget: string | null;
  spent: string;
  remaining: string | null;
  pct_used: string | null;
  status: BudgetStatus;
  /** O valor do mês é a exceção (não o padrão de todo mês). */
  month_only: boolean;
  /** A sobra dos meses anteriores, já contada em `remaining`, `pct_used` e `status`. */
  carried: string;
  /** A sobra passa para o mês seguinte. */
  carries: boolean;
};

export type MonthBudget = {
  month: string;
  lines: BudgetLine[];
  total_budget: string;
  total_spent: string;
};

/** Evento disparado quando Finanças muda (orçamento, lançamentos): o selo do menu relê. */
export const FINANCE_CHANGED_EVENT = "carteira:finance-changed";

export function financeChanged(): void {
  if (typeof window !== "undefined") window.dispatchEvent(new Event(FINANCE_CHANGED_EVENT));
}

export const getMonthBudget = (month: string) =>
  request<MonthBudget>(`/finance/budgets?month=${encodeURIComponent(month)}`);

/** `month` (AAAA-MM) grava só aquele mês; `null`, o padrão de todo mês. */
/** `carry`: a sobra passa para o mês seguinte (só no padrão; sem dizer, fica como estava). */
export const setBudget = (
  categoryId: string,
  amount: string,
  month: string | null,
  carry?: boolean,
) =>
  request<void>(`/finance/budgets/${encodeURIComponent(categoryId)}`, {
    method: "PUT",
    body: JSON.stringify({ amount, month, carry }),
    headers: { "Content-Type": "application/json" },
  });

/** Passa parte do orçamento de uma categoria para outra, só no mês. */
export const moveBudget = (month: string, from: string, to: string, amount: string) =>
  postJson<void>("/finance/budgets/move", {
    month,
    from_category_id: from,
    to_category_id: to,
    amount,
  });

/** Para que serve cada gasto do mês e o acumulado contra o normal, em reais. */
export type FinanceInsights = {
  natures: { nature: import("../finance").Nature | null; total: string }[];
  subcategories: { category_id: string; subcategory_id: string; total: string }[];
  pace: {
    /** Quantos meses fechados formam o normal (0 = ainda não há). */
    months: number;
    /** `spent` nulo depois de hoje. */
    days: { day: string; spent: string | null; normal: string | null }[];
  };
};
export const getFinanceInsights = (month: string) =>
  request<FinanceInsights>(`/finance/insights?month=${encodeURIComponent(month)}`);

/** O que já está comprometido em cada fatura a partir do mês. */
/** `transfer`: o banco diz só "transferência". `other`: o texto não diz. */
export type PaymentWay =
  "card" | "pix" | "transfer" | "boleto" | "debit" | "cash" | "fee" | "other";
/** O que a pessoa pode dizer: o cartão de crédito vem da conta. */
export type PaidWith = Exclude<PaymentWay, "card" | "other">;
export type WayEntry = {
  id: string;
  description: string;
  title: string | null;
  posted_on: string;
  amount: string;
  /** `null`: a que o texto do banco conta. */
  chosen: PaymentWay | null;
  /** Veio de outro lançamento com o mesmo texto, que a pessoa já tinha dito. */
  learned: boolean;
};
/** Por onde saiu o dinheiro do mês, em reais. */
export type PaymentWays = {
  /** Somam o gasto do mês; `installments`: do total, o que é parcela. */
  spent: {
    way: PaymentWay;
    account_id: string;
    total: string;
    installments: string;
    count: number;
    /** Vazio no cartão. */
    entries: WayEntry[];
  }[];
  /** Investido ou guardado, e o que voltou: não é gasto. Sem categoria: foi para a corretora. */
  saved: { account_id: string; category_id: string | null; saved: string; returned: string }[];
};
export const setPaidWith = (ids: string[], way: PaidWith | null) =>
  jsonRequest<void>("/finance/payment-ways", "PUT", { ids, way });
/** A forma de cada lançamento do período, fora transferências. */
export const listEntryWays = (month: string, wholeYear: boolean) =>
  request<{ transaction_id: string; way: PaymentWay }[]>(
    `/finance/entry-ways?month=${month}&whole_year=${wholeYear}`,
  );
export const getPaymentWays = (month: string) =>
  request<PaymentWays>(`/finance/payment-ways?month=${encodeURIComponent(month)}`);

export type UpcomingInvoice = {
  month: string;
  due: string;
  purchases: string;
  installments: string;
  total: string;
};
export const getUpcomingInvoices = (cardId: string, month: string) =>
  request<UpcomingInvoice[]>(
    `/finance/cards/${encodeURIComponent(cardId)}/upcoming?month=${encodeURIComponent(month)}`,
  );

export const deleteBudget = (categoryId: string, month: string | null) =>
  request<void>(
    `/finance/budgets/${encodeURIComponent(categoryId)}${month ? `?month=${encodeURIComponent(month)}` : ""}`,
    { method: "DELETE" },
  );

// --- Grupos do orçamento por % da receita (estilo AUVP) --------------------------

/** Um grupo no mês: a meta é a % da receita do mês (null = sem receita ainda). */
export type BudgetGroupLine = {
  id: string;
  name: string;
  percent: string;
  category_ids: string[];
  target: string | null;
  spent: string;
  remaining: string | null;
  pct_used: string | null;
  status: BudgetStatus;
};

export type MonthBudgetGroups = {
  month: string;
  income: string;
  /** Soma das % dos grupos (pode passar de 100). */
  allocated: string;
  /** Gasto das categorias fora de qualquer grupo. */
  ungrouped: string;
  groups: BudgetGroupLine[];
};

export type BudgetGroupInput = { name: string; percent: string; category_ids: string[] };

export const getBudgetGroups = (month: string) =>
  request<MonthBudgetGroups>(`/finance/budget-groups?month=${encodeURIComponent(month)}`);

export const createBudgetGroup = (input: BudgetGroupInput) =>
  request<{ id: string }>("/finance/budget-groups", {
    method: "POST",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });

export const updateBudgetGroup = (id: string, input: BudgetGroupInput) =>
  request<void>(`/finance/budget-groups/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(input),
    headers: { "Content-Type": "application/json" },
  });

export const deleteBudgetGroup = (id: string) =>
  request<void>(`/finance/budget-groups/${encodeURIComponent(id)}`, { method: "DELETE" });

// --- Previsão (Finanças F3b) ------------------------------------------------------

/** Gasto previsto: a cada `every_months` meses desde `start` (null = só uma vez), até `end`. */
export type Forecast = {
  id: string;
  name: string;
  category_id: string;
  amount: string;
  start: string;
  every_months: number | null;
  end: string | null;
  /** O próximo mês (a partir deste) em que acontece; null se já acabou. */
  next: string | null;
};

export type ForecastInput = Omit<Forecast, "id" | "next">;

export type ProjectionMonth = {
  month: string;
  forecast: string;
  installments: string;
  /** Gastos recorrentes do mês (em reais, contas ativas, sem os pulados). */
  recurring: string;
  budget: string;
  /**
   * O previsto, recorrentes e parcelas só das categorias com orçamento no mês: é o que se
   * compara com `budget` (o orçamento não cobre as outras categorias).
   */
  budgeted: string;
  categories: {
    category_id: string | null;
    forecast: string;
    installments: string;
    recurring: string;
  }[];
};

/** Previsão do mês escolhido; `realized` é o gasto que a realizou (null = em aberto). */
export type ForecastOccurrence = {
  forecast_id: string;
  name: string;
  category_id: string;
  amount: string;
  realized: string | null;
  /** O recorrente do mês que cobre a previsão (ela não conta naquele mês); null = nenhum. */
  covered_by: string | null;
};

/** Saldo projetado: o de hoje + receita média − o maior entre o gasto médio e o previsto. */
export type BalanceProjection = {
  start: string;
  income: string;
  expense: string;
  months_used: number;
  /** Meses da média em que pode faltar extrato. */
  incomplete: IncompleteMonth[];
  /** O que ainda falta entrar e sair no mês em curso: o resto já está em `start`. */
  income_left: string;
  expense_left: string;
  /** No fim de cada um dos 12 meses, na ordem de `months`. */
  balances: string[];
};

export type ForecastProjection = {
  month: string;
  months: ProjectionMonth[];
  occurrences: ForecastOccurrence[];
  /** Só quando a projeção começa no mês de hoje e houve movimento nos últimos 12 meses. */
  balance: BalanceProjection | null;
};

export const listForecasts = () => request<Forecast[]>("/finance/forecasts");

export const createForecast = (body: ForecastInput) =>
  request<Forecast>("/finance/forecasts", {
    method: "POST",
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
  });

export const updateForecast = (id: string, body: ForecastInput) =>
  request<Forecast>(`/finance/forecasts/${encodeURIComponent(id)}`, {
    method: "PUT",
    body: JSON.stringify(body),
    headers: { "Content-Type": "application/json" },
  });

export const deleteForecast = (id: string) =>
  request<void>(`/finance/forecasts/${encodeURIComponent(id)}`, { method: "DELETE" });

export const getForecastProjection = (month: string) =>
  request<ForecastProjection>(`/finance/forecast?month=${encodeURIComponent(month)}`);

/** Cofrinho de um gasto previsto que não é mensal, para a próxima vez (`due`). */
export type PiggyBank = {
  forecast_id: string;
  name: string;
  category_id: string;
  amount: string;
  due: string;
  /** Meses que ainda dá para guardar, contando este (no mínimo 1). */
  months_left: number;
  saved: string;
  missing: string;
  per_month: string;
};

export type PiggyBanks = { items: PiggyBank[]; per_month: string; saved: string };

export const getPiggyBanks = () => request<PiggyBanks>("/finance/piggy-banks");

/** Grava o total guardado (não o acréscimo) para o gasto do mês `due`. */
export const savePiggyBank = (forecastId: string, saved: string, due: string) =>
  request<void>(`/finance/piggy-banks/${encodeURIComponent(forecastId)}`, {
    method: "PUT",
    body: JSON.stringify({ saved, due }),
    headers: { "Content-Type": "application/json" },
  });

/** Gasto dos últimos 12 meses fechados contra os 12 anteriores, com o IPCA na mesma conta. */
export type PersonalInflation = {
  first: string;
  last: string;
  before: string;
  now: string;
  pct: string;
  /** Nulo sem o dado do Banco Central. */
  ipca_pct: string | null;
  /** `pct` nulo = sem gasto no ano anterior. */
  categories: { category_id: string | null; before: string; now: string; pct: string | null }[];
};

/** Nulo sem gasto em cada um dos 24 meses. */
export const getPersonalInflation = () =>
  request<PersonalInflation | null>("/finance/personal-inflation");

/** Um gasto do mês muito acima do comum (`usual`) da categoria. */
export type UnusualSpending = {
  id: string;
  posted_on: string;
  description: string;
  category_id: string;
  amount: string;
  usual: string;
  tags: string[];
};

export const listUnusualSpending = (month: string) =>
  request<UnusualSpending[]>(`/finance/unusual?month=${encodeURIComponent(month)}`);

// --- Cashback, pontos e milhas (Finanças) --------------------------------------------

export type Reward = {
  id: string;
  name: string;
  kind: "points" | "miles" | "cashback";
  /** Pontos e milhas inteiros ("12000.00"); cashback em reais. */
  balance: string;
  expiring: string | null;
  expires_on: string | null;
  result_year: number | null;
  returned: string | null;
  fee: string | null;
};
export type RewardInput = Omit<Reward, "id">;

const rewardUrl = (id: string) => `/finance/rewards/${encodeURIComponent(id)}`;

export const listRewards = () => request<Reward[]>("/finance/rewards");
export const createReward = (body: RewardInput) => postJson<Reward>("/finance/rewards", body);
export const updateReward = (id: string, body: RewardInput) =>
  jsonRequest<Reward>(rewardUrl(id), "PUT", body);
export const deleteReward = (id: string) => request<void>(rewardUrl(id), { method: "DELETE" });

// --- Lançamentos recorrentes (Finanças) ----------------------------------------------

/** O modelo que se repete; `amount` com sinal (saída negativa). Nada se lança sozinho. */
export type Recurring = {
  id: string;
  description: string;
  account_id: string;
  category_id: string | null;
  amount: string;
  /** Dia do mês (1 a 31); em mês mais curto vale o último dia. */
  day: number;
  every_months: number;
  start: string;
  end: string | null;
};

export type RecurringInput = Omit<Recurring, "id">;

/** `arrived`: já está nos lançamentos (veio do extrato, por exemplo). */
export type OccurrenceState = "open" | "posted" | "skipped" | "arrived";

export type RecurringOccurrence = {
  recurring_id: string;
  description: string;
  account_id: string;
  category_id: string | null;
  amount: string;
  date: string;
  state: OccurrenceState;
  /** O lançamento criado (`posted`) ou o que já a realizou (`arrived`). */
  transaction_id: string | null;
  /**
   * Em aberto ou que já veio: a média dos últimos lançamentos que o modelo criou (com o sinal
   * dele), para "outro valor". `null` sem histórico ou com a média igual ao valor do modelo.
   */
  suggested_amount: string | null;
  /** Quantos lançamentos entraram na média (0 sem sugestão). */
  suggested_count: number;
  /** O dia passou, o extrato da conta já foi além dele e ela não apareceu. */
  missing: boolean;
};

export const listRecurring = () => request<Recurring[]>("/finance/recurring");

export const createRecurring = (body: RecurringInput) =>
  postJson<Recurring>("/finance/recurring", body);

export const updateRecurring = (recurringId: string, body: RecurringInput) =>
  jsonRequest<Recurring>(`/finance/recurring/${id(recurringId)}`, "PUT", body);

export const deleteRecurring = (recurringId: string) =>
  jsonRequest<void>(`/finance/recurring/${id(recurringId)}`, "DELETE");

export const getRecurringDue = (month: string) =>
  request<RecurringOccurrence[]>(`/finance/recurring/due?month=${encodeURIComponent(month)}`);

/** Cria o lançamento do mês no dia previsto; `amount` (mesmo sentido) para a conta variável. */
export const postRecurring = (recurringId: string, month: string, amount?: string) =>
  postJson<{ transaction_id: string }>(
    `/finance/recurring/${id(recurringId)}/post`,
    amount === undefined ? { month } : { month, amount },
  );

export const skipRecurring = (recurringId: string, month: string) =>
  jsonRequest<void>(`/finance/recurring/${id(recurringId)}/skip`, "POST", { month });

export const reopenRecurring = (recurringId: string, month: string) =>
  jsonRequest<void>(
    `/finance/recurring/${id(recurringId)}/skip?month=${encodeURIComponent(month)}`,
    "DELETE",
  );

// --- Sugestões pelo histórico (Finanças) ---------------------------------------------

/** Gasto que volta a intervalos iguais: vira previsão se a pessoa aceitar. */
export type RecurringSuggestion = {
  pattern: string;
  category_id: string | null;
  amount: string;
  every_months: number;
  last: string;
  next: string;
  count: number;
  /** O dia do mês em que costuma cair (para virar recorrente). */
  day: number;
  /** A conta da cobrança mais recente; `null` quando está arquivada (sem como lançar). */
  account_id: string | null;
};

/** Texto repetido que nenhuma regra pega (categoria quando as escolhas à mão concordam). */
export type RuleSuggestion = { pattern: string; category_id: string | null; count: number };

/** Cobrança de preço estável cuja última veio pelo menos 5% acima da média das anteriores. */
export type PriceRise = {
  pattern: string;
  category_id: string | null;
  usual: string;
  amount: string;
  every_months: number;
  /** AAAA-MM da última cobrança. */
  month: string;
};

/** O que costuma vir uma vez e veio repetido no mês, com o mesmo valor. */
export type RepeatedCharge = {
  pattern: string;
  category_id: string | null;
  amount: string;
  count: number;
  month: string;
  days: number[];
  /** Quantas foram estornadas: `days` ainda as inclui, `count` não. */
  refunded: number;
};

/** Tarifas bancárias e IOF do ano, com os estornos abatidos. */
export type YearFees = {
  year: number;
  fees: string;
  iof: string;
  /** Juros, multa e encargos de atraso pagos. */
  interest: string;
  count: number;
  /** O que mais pesou, do maior para o menor. */
  top: { name: string; amount: string }[];
};

export type FinanceSuggestions = {
  recurring: RecurringSuggestion[];
  rules: RuleSuggestion[];
  price_rises: PriceRise[];
  repeated: RepeatedCharge[];
  fees: YearFees;
};

export const getFinanceSuggestions = () => request<FinanceSuggestions>("/finance/suggestions");

// --- Teto por etiqueta (Finanças) --------------------------------------------------------

export type TagLimit = {
  id: string;
  tag: string;
  amount: string;
  starts_on: string | null;
  ends_on: string | null;
  spent: string;
  /** Negativo quando passou do teto. */
  left: string;
  /** Quem ainda deve destes gastos; sem nome quando a pessoa não disse com quem dividiu. */
  owed: { who: string | null; amount: string }[];
};
export const listTagLimits = () => request<TagLimit[]>("/finance/tag-limits");
export const saveTagLimit = (body: Pick<TagLimit, "tag" | "amount" | "starts_on" | "ends_on">) =>
  jsonRequest<void>("/finance/tag-limits", "PUT", body);
export const deleteTagLimit = (limitId: string) =>
  jsonRequest<void>(`/finance/tag-limits/${encodeURIComponent(limitId)}`, "DELETE");
