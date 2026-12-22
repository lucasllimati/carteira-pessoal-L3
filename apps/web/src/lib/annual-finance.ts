/**
 * Retrospectiva do ano em Finanças (dinheiro do dia a dia), na página do Relatório anual.
 * Tudo em reais, a partir do que a API já entrega, sem endpoint novo:
 *
 * - os 12 meses do ano vêm de `closed` do resumo do **janeiro seguinte** (`closed` são os
 *   12 meses fechados antes do mês pedido), e os do ano anterior, do resumo de janeiro do
 *   próprio ano;
 * - o gasto por categoria vem de `/finance/spending-history` pedido para dezembro do ano
 *   (a janela de 12 meses é exatamente o ano).
 *
 * As duas séries já deixam de fora as transferências entre as contas da pessoa e o gasto
 * "Para terceiros (a receber)" (decisão D1). Contas em centavos (`decimal.ts`).
 */
import { divideMoney, percentOf, subtractMoney, sumMoney, toCents } from "./decimal";
import type { FinanceMonthFlow } from "./finance";
import { savingsRate } from "./insights";

const ZERO = /^-?0(\.0+)?$/;

function isZero(value: string): boolean {
  return ZERO.test(value);
}

function moved(flow: { income: string; expense: string }): boolean {
  return !isZero(flow.income) || !isZero(flow.expense);
}

/** Quantas categorias o ranking do gasto mostra. */
export const TOP_CATEGORIES = 5;

export type YearFlow = { month: string; income: string; expense: string; net: string };

export type AnnualFinance = {
  year: number;
  /** O ano ainda não acabou: os totais vão até hoje e o mês em curso fica fora dos destaques. */
  partial: boolean;
  /** Os meses do ano em reais (só até o mês de hoje, se o ano não acabou). */
  months: YearFlow[];
  income: string;
  expense: string;
  /** Receitas − gastos do ano (negativo = gastou mais do que entrou). */
  saved: string;
  /** % da receita que sobrou; `null` sem receita. */
  rate: string | null;
  /** Meses fechados com algum movimento (a base dos destaques e da média). */
  closedActive: number;
  /** Quantos deles entrou mais do que saiu. */
  blueMonths: number;
  averageExpense: string | null;
  /** Mês fechado de maior e de menor gasto; `null` com menos de dois meses fechados. */
  priciest: { month: string; amount: string } | null;
  lightest: { month: string; amount: string } | null;
  /** Receita, gasto e sobra do ano anterior inteiro (só em ano já encerrado e com movimento). */
  previous: { year: number; income: string; expense: string; saved: string } | null;
  topCategories: { categoryId: string | null; total: string; share: string }[];
  /** Soma do gasto das categorias (base das fatias). */
  categoriesTotal: string;
};

function yearFlows(flows: FinanceMonthFlow[], year: number): YearFlow[] {
  return flows
    .filter((f) => f.currency === "BRL" && f.month.startsWith(`${year}-`))
    .map((f) => ({
      month: f.month,
      income: f.income,
      expense: f.expense,
      net: subtractMoney(f.income, f.expense),
    }))
    .sort((a, b) => a.month.localeCompare(b.month));
}

function totals(flows: YearFlow[]) {
  const income = sumMoney(flows.map((f) => f.income));
  const expense = sumMoney(flows.map((f) => f.expense));
  return { income, expense, saved: subtractMoney(income, expense) };
}

function extreme(
  flows: YearFlow[],
  pick: (a: bigint, b: bigint) => boolean,
): { month: string; amount: string } | null {
  let best: YearFlow | null = null;
  for (const flow of flows) {
    if (best === null || pick(toCents(flow.expense), toCents(best.expense))) best = flow;
  }
  return best ? { month: best.month, amount: best.expense } : null;
}

/**
 * A retrospectiva do ano; `null` quando o ano não teve nenhum movimento em reais.
 *
 * `flows`: `closed` do resumo de janeiro do ano seguinte. `previousFlows`: `closed` do
 * resumo de janeiro do ano (ou `null` se não deu para buscar). `categories`: linhas do
 * histórico de gasto (já em ordem do maior para o menor).
 */
export function annualFinance(input: {
  year: number;
  today: string;
  flows: FinanceMonthFlow[];
  previousFlows: FinanceMonthFlow[] | null;
  categories: { category_id: string | null; total: string }[];
}): AnnualFinance | null {
  const { year, today } = input;
  const thisMonth = today.slice(0, 7);
  const partial = Number(today.slice(0, 4)) <= year;
  const months = yearFlows(input.flows, year).filter((f) => !partial || f.month <= thisMonth);
  if (!months.some(moved)) return null;

  const closedActive = months.filter((f) => moved(f) && (!partial || f.month < thisMonth));
  const spent = closedActive.filter((f) => !isZero(f.expense) && !f.expense.startsWith("-"));
  const total = totals(months);
  const expenseTotal = sumMoney(spent.map((f) => f.expense));

  const prior = input.previousFlows === null ? [] : yearFlows(input.previousFlows, year - 1);
  const previous = !partial && prior.some(moved) ? { year: year - 1, ...totals(prior) } : null;

  const ranked = input.categories.filter((c) => !isZero(c.total) && !c.total.startsWith("-"));
  const categoriesTotal = sumMoney(ranked.map((c) => c.total));
  return {
    year,
    partial,
    months,
    ...total,
    rate: savingsRate(months.map((f) => ({ ...f, currency: "BRL" as const }))),
    closedActive: closedActive.length,
    blueMonths: closedActive.filter((f) => toCents(f.income) > toCents(f.expense)).length,
    averageExpense: spent.length > 0 ? divideMoney(expenseTotal, spent.length) : null,
    priciest: spent.length >= 2 ? extreme(spent, (a, b) => a > b) : null,
    lightest: spent.length >= 2 ? extreme(spent, (a, b) => a < b) : null,
    previous,
    topCategories: ranked.slice(0, TOP_CATEGORIES).map((c) => ({
      categoryId: c.category_id,
      total: c.total,
      share: percentOf(c.total, categoriesTotal, 2) ?? "0",
    })),
    categoriesTotal,
  };
}
