/** Quanto custa por ano o que se repete: assinaturas primeiro. */
import type { Recurring, RecurringSuggestion } from "./api";
import { fromCents, sumMoney, toCents } from "./decimal";
import { type FinanceCategory, suggestionName } from "./finance";

export type YearlyCost = {
  key: string;
  name: string;
  /** Por vez, sem sinal. */
  amount: string;
  every: number;
  yearly: string;
  subscription: boolean;
  /** Achado no histórico, ainda sem cadastro. */
  found: boolean;
};

const IS_SUBSCRIPTION = /^(assinaturas?|streaming|mensalidades?)\b/i;

export function yearlyCosts(
  recurring: Recurring[],
  found: RecurringSuggestion[],
  {
    categories,
    accounts,
    month,
  }: {
    categories: FinanceCategory[];
    /** Só as contas em reais: outra moeda não se soma. */
    accounts: ReadonlySet<string>;
    month: string;
  },
): YearlyCost[] {
  const names = new Map(categories.map((c) => [c.id, c.name]));
  const row = (
    item: { category_id: string | null; amount: string; every_months: number },
    more: Pick<YearlyCost, "key" | "name" | "found">,
  ): YearlyCost => {
    const amount = item.amount.replace("-", "");
    return {
      ...more,
      amount,
      every: item.every_months,
      yearly: fromCents((toCents(amount) * BigInt(12)) / BigInt(item.every_months)),
      subscription: IS_SUBSCRIPTION.test(names.get(item.category_id ?? "") ?? ""),
    };
  };
  return [
    ...recurring
      .filter(
        (r) =>
          r.amount.startsWith("-") &&
          accounts.has(r.account_id) &&
          (r.end === null || r.end.slice(0, 7) >= month),
      )
      .map((r) => row(r, { key: r.id, name: r.description, found: false })),
    ...found.map((s) =>
      row(s, { key: `found-${s.pattern}`, name: suggestionName(s.pattern), found: true }),
    ),
  ].sort((a, b) =>
    a.subscription === b.subscription
      ? toCents(a.yearly) < toCents(b.yearly)
        ? 1
        : -1
      : a.subscription
        ? -1
        : 1,
  );
}

export const yearlyTotal = (rows: YearlyCost[]) => sumMoney(rows.map((r) => r.yearly));
