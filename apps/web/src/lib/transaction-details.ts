/** O que a linha de um lançamento conta além do nome: categoria e subcategoria, quem deve, fixo. */
import type { FinanceTransaction, Receivables, Subcategory } from "./api";
import type { FinanceCategory } from "./finance";

export type Debt = { who: string | null; amount: string };
export type People = {
  /** Gasto → quem ainda deve uma parte dele. */
  owes: ReadonlyMap<string, readonly Debt[]>;
  /** Entrada → quem pagou com ela. */
  paid: ReadonlyMap<string, string>;
};

export const NO_PEOPLE: People = { owes: new Map(), paid: new Map() };

export function peopleOf({ open, received }: Pick<Receivables, "open" | "received">): People {
  const owes = new Map<string, Debt[]>();
  for (const { expense, who, amount } of open)
    if (expense) owes.set(expense.id, [...(owes.get(expense.id) ?? []), { who, amount }]);
  const paid = new Map<string, string>();
  for (const { income, who } of received) if (income && who) paid.set(income.id, who);
  return { owes, paid };
}

/** "Cuidados pessoais › Cabeleireiro"; vazio sem categoria. */
export function pathOf(
  item: Pick<FinanceTransaction, "category_id" | "subcategory_id">,
  categories: readonly FinanceCategory[],
  subcategories: readonly Subcategory[],
): string {
  const category = categories.find((c) => c.id === item.category_id)?.name;
  if (!category) return "";
  const sub = subcategories.find((s) => s.id === item.subcategory_id)?.name;
  return sub ? `${category} › ${sub}` : category;
}

/** O marcado no lançamento vale; sem isso, vale o da subcategoria. */
export function isFixed(
  item: Pick<FinanceTransaction, "is_fixed" | "subcategory_id">,
  subcategories: readonly Subcategory[],
): boolean {
  return (
    item.is_fixed ?? subcategories.find((s) => s.id === item.subcategory_id)?.is_fixed ?? false
  );
}

/** O que a busca também olha: subcategoria e o nome de quem deve ou pagou. */
export function searchText(
  item: FinanceTransaction,
  subcategories: readonly Subcategory[],
  people: People,
): string {
  return [
    subcategories.find((s) => s.id === item.subcategory_id)?.name,
    ...(people.owes.get(item.id) ?? []).map((debt) => debt.who),
    people.paid.get(item.id),
  ]
    .filter(Boolean)
    .join(" ");
}
