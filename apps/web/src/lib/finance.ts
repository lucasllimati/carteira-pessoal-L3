/**
 * Finanças (ADR 0014): contas mudadas de mês, barras do resumo e textos. Sem conta com
 * `number`: valores chegam como string decimal e as somas são em centavos (`decimal.ts`).
 */
import { formatMoney, formatMonthLong, type CurrencyCode } from "./format";
import { progressPercent, subtractMoney, sumMoney } from "./decimal";
import { count, pick } from "./plural";

/** Para que serve um gasto (mesma lista da API). */
export const NATURES = [
  { value: "essential", label: "Essencial" },
  { value: "lifestyle", label: "Estilo de vida" },
  { value: "growth", label: "Estudo e carreira" },
  { value: "giving", label: "Presentes e doações" },
  { value: "fees", label: "Impostos e tarifas" },
  { value: "owed", label: "De outra pessoa" },
] as const;
export type Nature = (typeof NATURES)[number]["value"];

export type FinanceCategory = {
  id: string;
  kind: "expense" | "income";
  name: string;
  fallback: boolean;
  /** Fora dos totais de gasto e receita (ex.: investimentos). */
  neutral: boolean;
  /** Só nas de gasto; `null` = não definida. */
  nature?: Nature | null;
  /** Quando usar; sem texto na que a pessoa criou. */
  help?: string | null;
};

export type CategoryTotal = {
  category_id: string | null;
  kind: "expense" | "income";
  currency: CurrencyCode;
  total: string;
  count: number;
};

export type CategoryBar = {
  key: string;
  label: string;
  total: string;
  count: number;
  /** Largura da barra (0–100) em relação ao maior total do grupo. */
  width: number;
};

export const INSTITUTIONS: { value: string; label: string }[] = [
  { value: "inter", label: "Inter" },
  { value: "nubank", label: "Nubank" },
  { value: "bradesco", label: "Bradesco" },
  { value: "itau", label: "Itaú" },
  { value: "mercado_pago", label: "Mercado Pago" },
  { value: "caixa", label: "Caixa" },
  { value: "xp", label: "XP" },
  { value: "rico", label: "Rico" },
  { value: "amex", label: "Amex" },
  { value: "porto_seguro", label: "Porto Seguro" },
  { value: "outra", label: "Outra" },
];

export const ACCOUNT_KINDS: { value: string; label: string }[] = [
  { value: "checking", label: "Conta corrente ou de pagamento" },
  { value: "savings", label: "Poupança" },
  { value: "cash", label: "Dinheiro" },
  { value: "credit_card", label: "Cartão de crédito" },
];

/** Situação da fatura em palavras (nunca só cor). */
export const INVOICE_STATUS: Record<string, string> = {
  open: "Aberta",
  closed: "Fechada",
  paid: "Paga",
  overdue: "Vencida",
};

/** Quanto falta pagar da fatura (nunca negativo). */
export function invoiceRemaining(total: string, paid: string): string {
  const rest = subtractMoney(total, paid);
  return rest.startsWith("-") ? "0.00" : rest;
}

export function institutionLabel(value: string): string {
  return INSTITUTIONS.find((item) => item.value === value)?.label ?? "Outra";
}

/** "2026-11" + 1 → "2026-12"; −1 em janeiro volta para dezembro do ano anterior. */
export function shiftMonth(month: string, delta: number): string {
  const [year, value] = month.split("-").map(Number);
  const index = year * 12 + (value - 1) + delta;
  const next = Math.floor(index / 12);
  return `${next}-${String((index % 12) + 1).padStart(2, "0")}`;
}

export function currentMonth(now: Date = new Date()): string {
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}`;
}

/** Nome padrão da categoria do que se paga por alguém (igual ao `OWED_CATEGORY` da API). */
export const OWED_CATEGORY = "Para terceiros (a receber)";

/** A categoria "Para terceiros", pelo nome padrão; renomeada, volta a ser gasto comum (como na API). */
function owedCategoryId(categories: FinanceCategory[]): string | null {
  return categories.find((c) => c.kind === "expense" && c.name === OWED_CATEGORY)?.id ?? null;
}

/**
 * O que a pessoa pagou por outras pessoas no mês, numa moeda (null = nada ou sem a categoria).
 * Fica fora das barras de gasto, como fica fora do "saiu" e da taxa de poupança (D1).
 */
export function owedSpending(
  totals: CategoryTotal[],
  categories: FinanceCategory[],
  currency: CurrencyCode,
): string | null {
  const owed = owedCategoryId(categories);
  const row = totals.find(
    (t) =>
      t.category_id === owed && owed !== null && t.kind === "expense" && t.currency === currency,
  );
  return row && row.total !== "0.00" ? row.total : null;
}

/**
 * Barras do resumo: um tipo (gasto ou receita) numa moeda, do maior para o menor; "Sem
 * categoria" sempre no fim. Totais negativos (estorno maior que o gasto) ficam com barra
 * vazia, mas aparecem com o valor. Nos gastos, "Para terceiros" fica de fora (D1: não é
 * gasto da pessoa; `owedSpending` dá o valor), para o total bater com o "saiu" do mês.
 */
export function categoryBars(
  totals: CategoryTotal[],
  categories: FinanceCategory[],
  kind: "expense" | "income",
  currency: CurrencyCode,
): CategoryBar[] {
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const owed = kind === "expense" ? owedCategoryId(categories) : null;
  const rows = totals.filter(
    (t) => t.kind === kind && t.currency === currency && (owed === null || t.category_id !== owed),
  );
  const max = rows.reduce(
    (best, row) => (subtractMoney(row.total, best).startsWith("-") ? best : row.total),
    "0.00",
  );
  const bars = rows.map((row) => ({
    key: row.category_id ?? "none",
    label: row.category_id ? (names.get(row.category_id) ?? "Categoria apagada") : "Sem categoria",
    total: row.total,
    count: row.count,
    width: progressPercent(row.total, max),
  }));
  const named = bars.filter((bar) => bar.key !== "none");
  const none = bars.filter((bar) => bar.key === "none");
  return [...named.sort((a, b) => b.width - a.width || a.label.localeCompare(b.label)), ...none];
}

/** Total de um grupo de barras (string decimal). */
/** As `n` categorias com mais gasto (já em ordem nas barras), sem "Sem categoria" e sem estorno maior que o gasto. */
export function topSpending(bars: CategoryBar[], n = 3): CategoryBar[] {
  return bars
    .filter((bar) => bar.key !== "none" && !bar.total.startsWith("-") && bar.total !== "0.00")
    .slice(0, n);
}

export function barsTotal(bars: CategoryBar[]): string {
  return sumMoney(bars.map((bar) => bar.total));
}

/**
 * Quanto dos gastos do mês está sem categoria, em % inteiro (só para exibir): algo sem
 * categoria nunca aparece como 0%. Null quando tudo tem categoria ou o total não é positivo.
 */
export function uncategorizedShare(bars: CategoryBar[]): number | null {
  const none = Number(bars.find((bar) => bar.key === "none")?.total ?? "0");
  const all = Number(barsTotal(bars));
  if (none <= 0 || all <= 0) return null;
  return Math.min(100, Math.max(1, Math.round((none / all) * 100)));
}

/** Diferença entre o saldo calculado e o do banco (null quando não há o do banco). */
export function balanceGap(balance: string, bank: string | null): string | null {
  if (bank === null) return null;
  const gap = subtractMoney(balance, bank);
  return /^-?0\.00$/.test(gap) ? null : gap;
}

/** Receitas e gastos de um mês numa moeda (`trend` do resumo; gasto já com estornos). */
export type FinanceMonthFlow = {
  month: string;
  currency: CurrencyCode;
  income: string;
  expense: string;
};

type AccountBalance = {
  kind: string;
  currency: CurrencyCode;
  balance: string;
  archived: boolean;
};

export type MoneyPosition = {
  currency: CurrencyCode;
  /** Soma das contas que não são cartão. */
  cash: string;
  /** Soma dos saldos dos cartões (negativo = o que se deve). */
  cards: string;
  hasCards: boolean;
  /** Os cartões juntos devem (valor positivo) ou têm crédito (pagou a mais). */
  cardsState: { kind: "owed" | "credit"; amount: string } | null;
};

/** Quanto há nas contas e quanto os cartões devem, por moeda (real primeiro). */
export function moneyPositions(accounts: AccountBalance[]): MoneyPosition[] {
  const active = accounts.filter((a) => !a.archived);
  const currencies = [...new Set(active.map((a) => a.currency))].sort((a, b) =>
    a === "BRL" ? -1 : b === "BRL" ? 1 : a.localeCompare(b),
  );
  return currencies.map((currency) => {
    const mine = active.filter((a) => a.currency === currency);
    const cards = mine.filter((a) => a.kind === "credit_card");
    const total = sumMoney(cards.map((a) => a.balance));
    const zero = /^-?0\.00$/.test(total);
    return {
      currency,
      cash: sumMoney(mine.filter((a) => a.kind !== "credit_card").map((a) => a.balance)),
      cards: total,
      hasCards: cards.length > 0,
      cardsState:
        cards.length === 0
          ? null
          : total.startsWith("-") && !zero
            ? { kind: "owed", amount: total.slice(1) }
            : { kind: zero ? "owed" : "credit", amount: zero ? "0.00" : total },
    };
  });
}

/** Receitas, gastos e o que sobrou (receitas − gastos) no mês, ou `null` fora da série. */
export function monthResult(
  trend: FinanceMonthFlow[],
  month: string,
  currency: CurrencyCode,
): { income: string; expense: string; net: string } | null {
  const flow = trend.find((f) => f.month === month && f.currency === currency);
  if (!flow) return null;
  return {
    income: flow.income,
    expense: flow.expense,
    net: subtractMoney(flow.income, flow.expense),
  };
}

/**
 * Situação do orçamento em palavras (nunca só cor) e o que falta ou quanto passou, com o
 * valor em string decimal para `formatMoney`.
 */
export function budgetText(line: { status: string; remaining: string | null }): {
  label: string;
  verb: "falta" | "passou" | null;
  amount: string | null;
} {
  const label =
    line.status === "over"
      ? "Estourou"
      : line.status === "warn"
        ? "Perto do limite"
        : line.status === "ok"
          ? "Dentro"
          : "Sem orçamento";
  if (line.remaining === null) return { label, verb: null, amount: null };
  return line.remaining.startsWith("-")
    ? { label, verb: "passou", amount: line.remaining.slice(1) }
    : { label, verb: "falta", amount: line.remaining };
}

const MONTH_NAMES = [
  "janeiro",
  "fevereiro",
  "março",
  "abril",
  "maio",
  "junho",
  "julho",
  "agosto",
  "setembro",
  "outubro",
  "novembro",
  "dezembro",
];

/**
 * O mês da Previsão em números: quantas ocorrências foram realizadas, quantas um recorrente
 * cobre (a previsão não conta naquele mês) e o que segue em aberto, com o valor. Realizada
 * vale mais que coberta: uma só categoria por ocorrência.
 */
export function forecastMonthStatus(
  occurrences: { amount: string; realized: string | null; covered_by: string | null }[],
) {
  const open = occurrences.filter((o) => o.realized === null && o.covered_by === null);
  const covered = occurrences.filter((o) => o.realized === null && o.covered_by !== null);
  return {
    total: occurrences.length,
    realized: occurrences.length - open.length - covered.length,
    covered: covered.length,
    open: open.length,
    openAmount: sumMoney(open.map((o) => o.amount)),
  };
}

/** `planned`: previsto e recorrentes juntos (a barra do gráfico); `total`: com as parcelas. */
export function projectionMonthTotals(month: {
  forecast: string;
  installments: string;
  recurring: string;
}) {
  const planned = sumMoney([month.forecast, month.recurring]);
  return { planned, total: sumMoney([planned, month.installments]) };
}

/**
 * O orçamento do mês contra o previsto das categorias que têm orçamento (`budgeted`): o
 * orçamento não cobre as outras, então o total de todas elas não é o que se compara. `room`
 * é a folga (negativa quando passa); sem orçamento no mês não há comparação.
 */
export function budgetComparison(month: { budget: string; budgeted: string }) {
  const hasBudget = month.budget !== "0.00";
  const room = subtractMoney(month.budget, month.budgeted);
  return { hasBudget, room, over: hasBudget && room.startsWith("-") };
}

/**
 * O previsto do mês separado no que tem orçamento (`budgeted`) e no que não tem: o gráfico
 * desenha as duas partes, e só a primeira é comparada com o traço do orçamento. A segunda
 * nunca fica negativa, mesmo que os números cheguem inconsistentes.
 */
export function budgetSplit(month: { total: string; budgeted: string }) {
  const outside = subtractMoney(month.total, month.budgeted);
  return { inside: month.budgeted, outside: outside.startsWith("-") ? "0.00" : outside };
}

/**
 * A recorrência de uma previsão como as pessoas falam: "Todo mês", "A cada 2 meses",
 * "Todo ano em janeiro", "A cada 2 anos, em agosto", "Só em fevereiro de 2027", e
 * ", até junho de 2027" quando tem fim.
 */
export function recurrenceText(item: {
  start: string;
  every_months: number | null;
  end: string | null;
}): string {
  const every = item.every_months;
  const monthName = MONTH_NAMES[Number(item.start.slice(5, 7)) - 1];
  if (every === null) return `Só em ${formatMonthLong(item.start)}`;
  const base =
    every === 1
      ? "Todo mês"
      : every === 12
        ? `Todo ano em ${monthName}`
        : every % 12 === 0
          ? `A cada ${every / 12} anos, em ${monthName}`
          : `A cada ${every} meses`;
  return item.end ? `${base}, até ${formatMonthLong(item.end)}` : base;
}

/** Faixa de valor de uma regra em palavras ("de R$ 100,00 a R$ 500,00"); sem faixa, null. */
export function ruleRangeText(
  min: string | null,
  max: string | null,
  currency: CurrencyCode,
  hidden: boolean,
): string | null {
  const money = (value: string) => formatMoney(value, currency, hidden);
  if (min && max) return `de ${money(min)} a ${money(max)}`;
  if (min) return `a partir de ${money(min)}`;
  if (max) return `até ${money(max)}`;
  return null;
}

function plain(text: string): string {
  return text
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase()
    .trim();
}

/** Regras cujo texto ou categoria contém a busca (sem caixa e sem acento). */
export function filterRules<T extends { pattern: string; category_id: string }>(
  rules: T[],
  query: string,
  names: Map<string, string>,
): T[] {
  const wanted = plain(query);
  if (!wanted) return rules;
  return rules.filter(
    (rule) =>
      plain(rule.pattern).includes(wanted) ||
      plain(names.get(rule.category_id) ?? "").includes(wanted),
  );
}

/** Nome de previsão a partir do texto do banco ("CONTA DE LUZ" → "Conta de luz"), até 80. */
export function suggestionName(pattern: string): string {
  const lower = pattern.toLocaleLowerCase("pt-BR").trim();
  return (lower.charAt(0).toLocaleUpperCase("pt-BR") + lower.slice(1)).slice(0, 80);
}

export type CalendarDay = { day: number; iso: string; income: string; expense: string };

/**
 * O mês em semanas de domingo a sábado (`null` fora do mês), cada dia com o que entrou e
 * saiu (zero quando não houve movimento). As datas são do calendário, sem fuso.
 */
export function calendarWeeks(
  month: string,
  days: { day: string; income: string; expense: string }[],
): (CalendarDay | null)[][] {
  const [year, number] = month.split("-").map(Number);
  const first = new Date(Date.UTC(year, number - 1, 1)).getUTCDay();
  const length = new Date(Date.UTC(year, number, 0)).getUTCDate();
  const byDay = new Map(days.map((d) => [d.day, d]));
  const cells: (CalendarDay | null)[] = Array.from({ length: first }, () => null);
  for (let day = 1; day <= length; day += 1) {
    const iso = `${month}-${String(day).padStart(2, "0")}`;
    const found = byDay.get(iso);
    cells.push({ day, iso, income: found?.income ?? "0.00", expense: found?.expense ?? "0.00" });
  }
  while (cells.length % 7 !== 0) cells.push(null);
  return Array.from({ length: cells.length / 7 }, (_, i) => cells.slice(i * 7, i * 7 + 7));
}

/**
 * O resumo de um arquivo do lote: novos, repetidos, entradas e saídas novas e o período.
 * `recurring` conta as linhas novas que parecem um lançamento já criado por um recorrente;
 * com `skipRecurring` (o padrão da importação) elas ficam fora dos novos e dos totais.
 */
export function batchFileSummary(
  rows: {
    posted_on: string;
    amount: string;
    duplicate: boolean;
    recurring?: object | null;
  }[],
  skipRecurring = true,
) {
  const unseen = rows.filter((row) => !row.duplicate);
  const recurring = unseen.filter((row) => row.recurring).length;
  const fresh = skipRecurring ? unseen.filter((row) => !row.recurring) : unseen;
  const days = rows.map((row) => row.posted_on).sort();
  return {
    fresh: fresh.length,
    duplicates: rows.length - unseen.length,
    recurring,
    income: sumMoney(fresh.filter((r) => !r.amount.startsWith("-")).map((r) => r.amount)),
    expense: sumMoney(fresh.filter((r) => r.amount.startsWith("-")).map((r) => r.amount.slice(1))),
    first: days[0] ?? null,
    last: days[days.length - 1] ?? null,
  };
}

/** A situação de uma linha da prévia: já existe, fica de fora (recorrente) ou é nova. */
export function rowStatus(
  row: { duplicate: boolean; recurring?: object | null },
  skipRecurring: boolean,
): "já existe" | "fica de fora" | "nova" {
  if (row.duplicate) return "já existe";
  return row.recurring && skipRecurring ? "fica de fora" : "nova";
}

/**
 * Como trazer de volta as linhas que a importação deixou de fora por já estarem no app (de um
 * recorrente, digitadas ou de outro arquivo): o arquivo fica registrado, então é preciso desfazer a importação (em
 * Extratos importados) e importar de novo sem a opção.
 */
export function recurringSkippedText(skipped: number): string {
  return `${count(skipped, "linha ficou", "linhas ficaram")} de fora por já ${pick(skipped, "estar", "estarem")} no app. Para importar ${pick(skipped, "essa linha", "essas linhas")} mesmo assim, desfaça a importação em Extratos importados e importe de novo sem deixar de fora.`;
}

export type FirstStep = {
  id: "account" | "entries" | "categorize" | "budget" | "forecast";
  title: string;
  hint: string;
  tab: "accounts" | "import" | "transactions" | "budget" | "forecast";
  done: boolean;
};

/** Os primeiros passos em Finanças, na ordem em que um destrava o outro. */
export function firstSteps(state: {
  entries: number;
  categorized: boolean;
  budgets: boolean;
  forecasts: boolean;
}): FirstStep[] {
  return [
    {
      id: "account",
      title: "Cadastrar uma conta",
      hint: "O banco, o cartão ou o dinheiro na carteira.",
      tab: "accounts",
      done: true,
    },
    {
      id: "entries",
      title: "Trazer os lançamentos",
      hint: "Importe o extrato do banco (vários arquivos de uma vez) ou lance à mão.",
      tab: "import",
      done: state.entries > 0,
    },
    {
      id: "categorize",
      title: "Dar categoria aos gastos",
      hint: "Escolha a categoria num lançamento e use “Aplicar a parecidos”.",
      tab: "transactions",
      done: state.categorized,
    },
    {
      id: "budget",
      title: "Definir um orçamento",
      hint: "Quanto pode gastar por mês em uma categoria.",
      tab: "budget",
      done: state.budgets,
    },
    {
      id: "forecast",
      title: "Prever um gasto que volta",
      hint: "Aluguel, IPVA, uma assinatura.",
      tab: "forecast",
      done: state.forecasts,
    },
  ];
}

/** Nomes das abas no endereço (`/financas?aba=importar`), em português. */
export const TAB_SLUGS = {
  resumo: "summary",
  saldo: "balance",
  tendencias: "trends",
  lancamentos: "transactions",
  conciliar: "reconcile",
  rendas: "incomes",
  lembretes: "reminders",
  receber: "receivables",
  orcamento: "budget",
  previsao: "forecast",
  cartoes: "cards",
  dividas: "loans",
  garantias: "warranties",
  regras: "rules",
  contas: "accounts",
  importar: "import",
  bancos: "banks",
} as const;

export function tabFromQuery(value: string | null) {
  return TAB_SLUGS[value as keyof typeof TAB_SLUGS] ?? "summary";
}

/** O próximo vencimento (AAAA-MM-DD) de um cartão que vence no dia `dueDay`; dia que o
 * mês não tem vira o último. Datas de calendário, sem fuso. */
export function nextDueDate(today: string, dueDay: number): string {
  const [year, month] = today.split("-").map(Number);
  const on = (offset: number) => {
    const last = new Date(Date.UTC(year, month + offset, 0)).getUTCDate();
    const day = new Date(Date.UTC(year, month - 1 + offset, Math.min(dueDay, last)));
    return day.toISOString().slice(0, 10);
  };
  const here = on(0);
  return here >= today ? here : on(1);
}

/** O mês (AAAA-MM) do lançamento novo mais recente de uma prévia; sem novos, null. */
export function latestMonth(rows: { posted_on: string; duplicate: boolean }[]): string | null {
  const days = rows
    .filter((row) => !row.duplicate)
    .map((row) => row.posted_on)
    .sort();
  return days[days.length - 1]?.slice(0, 7) ?? null;
}
