/**
 * Conciliar: de onde veio a renda do mês e qual gasto cada reembolso devolve. Só contas de
 * texto decimal; o que decide os totais é a API.
 */
import type { FinanceTransaction, Reconciliation } from "./api";
import { subtractMoney, sumMoney } from "./decimal";
import { barsTotal, categoryBars, type CategoryBar, type FinanceCategory } from "./finance";
import type { CurrencyCode } from "./format";

const positive = (value: string) => value.replace(/^-/, "");

/** O que sobra de um lançamento depois dos reembolsos ligados, sem sinal. */
export const leftOf = (item: Pick<FinanceTransaction, "amount" | "reimbursed">) =>
  subtractMoney(positive(item.amount), item.reimbursed);

export type MonthMoney = {
  currency: CurrencyCode;
  /** A renda por origem (categoria de receita), da maior para a menor. */
  sources: CategoryBar[];
  income: string;
  /** Entradas do mês que ainda somam como renda sem ter origem. */
  loose: string;
  spent: string;
  /** Renda menos gastos, sem as entradas soltas. */
  left: string;
};

/** Uma linha por moeda com movimento no mês. */
export function monthMoney(data: Reconciliation, categories: FinanceCategory[]): MonthMoney[] {
  const currencies = [
    ...new Set([...data.totals, ...data.loose].map((item) => item.currency)),
  ].sort() as CurrencyCode[];
  return currencies.map((currency) => {
    const loose = sumMoney(data.loose.filter((t) => t.currency === currency).map(leftOf));
    const bars = categoryBars(data.totals, categories, "income", currency);
    // "Reembolsos" sem o gasto ligado está entre as soltas, não é uma origem.
    const undecided = new Set<string>(["none"]);
    for (const c of categories)
      if (c.kind === "income" && c.name === "Reembolsos") undecided.add(c.id);
    const sources = bars.filter((bar) => !undecided.has(bar.key));
    const income = barsTotal(sources);
    const spent = barsTotal(categoryBars(data.totals, categories, "expense", currency));
    return { currency, sources, income, loose, spent, left: subtractMoney(income, spent) };
  });
}

const plain = (text: string) =>
  text
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();

const day = (iso: string) => Date.parse(`${iso}T00:00:00Z`);

/**
 * Os gastos que uma entrada pode devolver: da mesma moeda, os mais perto dela primeiro (o que
 * foi pago antes vem na frente do que foi pago depois). A busca olha o texto e o valor.
 */
export function expensesFor(
  income: FinanceTransaction,
  expenses: FinanceTransaction[],
  search: string,
): FinanceTransaction[] {
  const wanted = plain(search.trim());
  const at = day(income.posted_on);
  const distance = (item: FinanceTransaction) => {
    const gap = at - day(item.posted_on);
    return gap >= 0 ? gap : -gap * 10;
  };
  return expenses
    .filter(
      (item) =>
        item.currency === income.currency &&
        (wanted === "" ||
          plain(item.description).includes(wanted) ||
          item.amount.replace(".", ",").includes(wanted.replace(/\./g, ""))),
    )
    .sort((a, b) => distance(a) - distance(b));
}
