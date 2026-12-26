/**
 * Conciliar: de onde veio a renda do mês e qual gasto cada reembolso devolve. Só contas de
 * texto decimal; o que decide os totais é a API.
 */
import type { FinanceTransaction, Reconciliation } from "./api";
import { divideMoney, subtractMoney, sumMoney, toCents } from "./decimal";
import { barsTotal, categoryBars, type CategoryBar, type FinanceCategory } from "./finance";
import type { CurrencyCode } from "./format";

const positive = (value: string) => value.replace(/^-/, "");

/** O que sobra de um lançamento depois dos reembolsos ligados, sem sinal. */
export const leftOf = (item: Pick<FinanceTransaction, "amount" | "reimbursed">) =>
  subtractMoney(positive(item.amount), item.reimbursed);

/** Num gasto dividido, o que ainda vão devolver; "0.00" se já voltou ou não foi dividido. */
export function missingOf(item: FinanceTransaction): string {
  if (item.own_share === null) return "0.00";
  const missing = subtractMoney(leftOf(item), item.own_share);
  return missing.startsWith("-") ? "0.00" : missing;
}

/** Quanto do gasto conta: a parte da pessoa, ou menos se devolveram mais que o combinado. */
export const ownOf = (item: FinanceTransaction) => subtractMoney(leftOf(item), missingOf(item));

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

/** As entradas sem origem que somam como renda. No cartão, a entrada é estorno ou pagamento. */
export function looseIncome(data: Reconciliation, cards: ReadonlySet<string>) {
  const pending = new Set(data.pending);
  return data.transactions.filter(
    (t) => pending.has(t.id) && !t.amount.startsWith("-") && !cards.has(t.account_id),
  );
}

/** Uma linha por moeda com movimento no mês. `loose`: de `looseIncome`. */
export function monthMoney(
  data: Reconciliation,
  unknown: FinanceTransaction[],
  categories: FinanceCategory[],
): MonthMoney[] {
  const currencies = [
    ...new Set([...data.totals, ...unknown].map((item) => item.currency)),
  ].sort() as CurrencyCode[];
  return currencies.map((currency) => {
    const loose = sumMoney(unknown.filter((t) => t.currency === currency).map(leftOf));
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
 * O outro lado de um reembolso: os gastos que uma entrada pode devolver ou as entradas que
 * podem devolver um gasto. Da mesma moeda, os mais perto primeiro (na ordem natural, o gasto
 * antes da entrada, vem na frente). A busca olha o texto e o valor.
 */
export function otherSides(
  item: FinanceTransaction,
  candidates: FinanceTransaction[],
  search: string,
): FinanceTransaction[] {
  const wanted = plain(search.trim());
  const at = day(item.posted_on);
  const order = item.amount.startsWith("-") ? -1 : 1;
  const distance = (other: FinanceTransaction) => {
    const gap = (at - day(other.posted_on)) * order;
    return gap >= 0 ? gap : -gap * 10;
  };
  return candidates
    .filter(
      (other) =>
        other.currency === item.currency &&
        (wanted === "" ||
          plain(other.description).includes(wanted) ||
          other.amount.replace(".", ",").includes(wanted.replace(/\./g, ""))),
    )
    .sort((a, b) => distance(a) - distance(b));
}

const MAX_PEOPLE = 6;
const SUGGEST_DAYS = 15;

/** `amount` é `total` dividido por 1 a 6 pessoas, com um centavo de folga? */
function isPart(amount: string, total: string, from: number): boolean {
  for (let people = from; people <= MAX_PEOPLE; people += 1) {
    const gap = toCents(subtractMoney(amount, divideMoney(total, people)));
    if (gap >= BigInt(-1) && gap <= BigInt(1)) return true;
  }
  return false;
}

/**
 * O gasto que combina com uma entrada: primeiro um dividido em que ela é o que falta (ou uma
 * parte igual do que falta); depois um gasto dos 15 dias antes de que ela é o valor inteiro ou
 * uma parte igual. É só sugestão: quem liga é a pessoa.
 */
export function suggestExpense(
  income: FinanceTransaction,
  expenses: FinanceTransaction[],
): FinanceTransaction | null {
  if (income.amount.startsWith("-")) return null;
  const amount = leftOf(income);
  if (toCents(amount) <= BigInt(0)) return null;
  const before = otherSides(income, expenses, "").filter((e) => e.posted_on <= income.posted_on);
  const shared = before.find((e) => {
    const missing = missingOf(e);
    return missing !== "0.00" && isPart(amount, missing, 1);
  });
  if (shared) return shared;
  const recent = (e: FinanceTransaction) =>
    day(income.posted_on) - day(e.posted_on) <= SUGGEST_DAYS * 86_400_000;
  return (
    before.find(
      (e) => e.own_share === null && recent(e) && isPart(amount, positive(e.amount), 1),
    ) ?? null
  );
}

const TRANSFER_DAYS = 3;

/** O mesmo valor no sentido contrário, em outra conta e em até 3 dias: parece transferência. */
export function transferPair(
  item: FinanceTransaction,
  all: FinanceTransaction[],
): FinanceTransaction | null {
  if (item.transfer_id || item.reimbursed !== "0.00" || item.own_share !== null) return null;
  const wanted = item.amount.startsWith("-") ? positive(item.amount) : `-${item.amount}`;
  const gap = (other: FinanceTransaction) => Math.abs(day(other.posted_on) - day(item.posted_on));
  const found = all
    .filter(
      (other) =>
        other.amount === wanted &&
        other.currency === item.currency &&
        other.account_id !== item.account_id &&
        !other.transfer_id &&
        other.reimbursed === "0.00" &&
        other.own_share === null &&
        gap(other) <= TRANSFER_DAYS * 86_400_000,
    )
    .sort((a, b) => gap(a) - gap(b));
  return found[0] ?? null;
}

/** O que a transação é, numa palavra; `null` quando ainda falta dizer. */
export function whatIs(
  item: FinanceTransaction,
  pending: ReadonlySet<string>,
  categories: ReadonlyMap<string, FinanceCategory>,
): string | null {
  if (item.transfer_id) return "Transferência entre contas";
  if (pending.has(item.id)) return null;
  if (!item.amount.startsWith("-") && leftOf(item) === "0.00") return "Reembolso";
  const category = item.category_id ? categories.get(item.category_id) : undefined;
  if (!category) return "Reembolsado por inteiro";
  if (category.neutral) return `${category.name} (fora dos totais)`;
  return category.name;
}

export type ReconcileFilter = {
  show: "pending" | "in" | "out" | "all";
  account: string;
  search: string;
};

/** As transações da lista, das mais novas para as mais antigas (a ordem da API). */
export function filterTransactions(
  items: FinanceTransaction[],
  pending: ReadonlySet<string>,
  { show, account, search }: ReconcileFilter,
): FinanceTransaction[] {
  const wanted = plain(search.trim());
  return items.filter((item) => {
    const out = item.amount.startsWith("-");
    if (show === "pending" && !pending.has(item.id)) return false;
    if ((show === "in" && out) || (show === "out" && !out)) return false;
    if (account !== "" && item.account_id !== account) return false;
    return (
      wanted === "" ||
      plain(item.description).includes(wanted) ||
      item.amount.replace(".", ",").includes(wanted.replace(/\./g, ""))
    );
  });
}

export type CategoryGroup = {
  name: string;
  items: FinanceTransaction[];
  /** Soma do grupo inteiro, uma por moeda, com sinal. */
  totals: { currency: FinanceTransaction["currency"]; total: string }[];
};

const NO_CATEGORY = "Sem categoria";

/** As transações pelas categorias da pessoa: primeiro as sem categoria, depois em ordem
 * alfabética. Dentro de cada uma, a ordem recebida. */
export function byCategory(
  items: FinanceTransaction[],
  categories: ReadonlyMap<string, FinanceCategory>,
): CategoryGroup[] {
  const groups = new Map<string, FinanceTransaction[]>();
  for (const item of items) {
    const name = item.transfer_id
      ? "Transferências entre contas"
      : (item.category_id && categories.get(item.category_id)?.name) || NO_CATEGORY;
    groups.set(name, [...(groups.get(name) ?? []), item]);
  }
  const first = (name: string) => (name === NO_CATEGORY ? 0 : 1);
  return [...groups]
    .sort(([a], [b]) => first(a) - first(b) || a.localeCompare(b, "pt-BR"))
    .map(([name, rows]) => ({
      name,
      items: rows,
      totals: [...new Set(rows.map((row) => row.currency))].map((currency) => ({
        currency,
        total: sumMoney(rows.filter((row) => row.currency === currency).map((row) => row.amount)),
      })),
    }));
}
