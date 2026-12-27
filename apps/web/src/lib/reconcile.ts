/**
 * O que falta resolver em Lançamentos: de onde veio a renda do mês e qual gasto cada reembolso devolve. Só contas de
 * texto decimal; o que decide os totais é a API.
 */
import type { CategoryGuess, FinanceTransaction, Reconciliation } from "./api";
import { subtractMoney, sumMoney, toCents } from "./decimal";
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
    // "Reembolsos" sem o gasto ligado não é uma origem; o troco dos já ligados é.
    const refunds = new Set<string>(["none"]);
    for (const c of categories)
      if (c.kind === "income" && c.name === "Reembolsos") refunds.add(c.id);
    const change = subtractMoney(
      barsTotal(bars.filter((bar) => refunds.has(bar.key))),
      sumMoney(
        unknown
          .filter((t) => t.currency === currency && refunds.has(t.category_id ?? "none"))
          .map(leftOf),
      ),
    );
    const sources = bars.filter((bar) => !refunds.has(bar.key));
    if (toCents(change) > BigInt(0))
      sources.push({
        key: "change",
        label: "Troco de reembolsos",
        total: change,
        count: 0,
        width: 0,
      });
    const income = barsTotal(sources);
    const spent = barsTotal(categoryBars(data.totals, categories, "expense", currency));
    return { currency, sources, income, loose, spent, left: subtractMoney(income, spent) };
  });
}

const day = (iso: string) => Date.parse(`${iso}T00:00:00Z`);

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

/** O próximo da fila "resolver uma por uma": o primeiro que falta, fora os pulados. */
export function nextPending(
  order: FinanceTransaction[],
  pending: ReadonlySet<string>,
  skipped: ReadonlySet<string>,
): FinanceTransaction | null {
  return order.find((item) => pending.has(item.id) && !skipped.has(item.id)) ?? null;
}

/** O que o app acha que um lançamento por resolver é: uma pergunta, um "sim". */
export type Hint =
  | { kind: "transfer"; other: FinanceTransaction }
  | { kind: "refund"; expense: FinanceTransaction }
  /** Com outras entradas, fecha um gasto: `others` são as outras, `ids` todas. */
  | { kind: "sum"; expense: FinanceTransaction; others: FinanceTransaction[]; ids: string[] }
  | { kind: "category"; guess: CategoryGuess };

/** Uma dúvida por lançamento: transferência, devolução, soma de devoluções e, por fim, categoria. */
export function hintsOf(data: Reconciliation): Map<string, Hint> {
  const refunds = new Map(data.suggestions.map((s) => [s.income_id, s.expense]));
  const guesses = new Map(data.guesses.map((g) => [g.transaction_id, g]));
  const byId = new Map(data.transactions.map((t) => [t.id, t]));
  const sums = new Map(
    data.sums.flatMap((sum) =>
      sum.income_ids.map(
        (id) =>
          [
            id,
            {
              kind: "sum" as const,
              expense: sum.expense,
              ids: sum.income_ids,
              others: sum.income_ids.flatMap((other) => {
                const item = other === id ? undefined : byId.get(other);
                return item ? [item] : [];
              }),
            },
          ] as const,
      ),
    ),
  );
  const pending = new Set(data.pending);
  const found = new Map<string, Hint>();
  for (const item of data.transactions) {
    if (!pending.has(item.id)) continue;
    const other = transferPair(item, data.transactions);
    const expense = refunds.get(item.id);
    const sum = sums.get(item.id);
    const guess = guesses.get(item.id);
    if (other) found.set(item.id, { kind: "transfer", other });
    else if (expense) found.set(item.id, { kind: "refund", expense });
    else if (sum) found.set(item.id, sum);
    else if (guess) found.set(item.id, { kind: "category", guess });
  }
  return found;
}

export type CategoryGroup = {
  name: string;
  items: FinanceTransaction[];
  /** Soma do grupo inteiro, uma por moeda, com sinal. */
  totals: { currency: FinanceTransaction["currency"]; total: string }[];
};

export const NO_CATEGORY = "Sem categoria";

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
