/** As maiores subcategorias de cada categoria, para dizer de que o gasto foi feito. */
import type { Subcategory, SubcategorySpending } from "./api";

const TOP = 3;

export type SubSpent = { name: string; total: string };

/** Por categoria, as três maiores; a lista já vem do maior para o menor. */
export function topSubcategories(
  rows: readonly SubcategorySpending[],
  subcategories: readonly Subcategory[],
): Map<string, SubSpent[]> {
  const names = new Map(subcategories.map((s) => [s.id, s.name]));
  const out = new Map<string, SubSpent[]>();
  for (const { category_id, subcategory_id, total } of rows) {
    const name = names.get(subcategory_id);
    const list = out.get(category_id) ?? [];
    if (name === undefined || list.length === TOP) continue;
    out.set(category_id, [...list, { name, total }]);
  }
  return out;
}

export const subcategoryLine = (
  items: readonly SubSpent[] | undefined,
  money: (value: string) => string,
) => (items ?? []).map(({ name, total }) => `${name} ${money(total)}`).join(" · ");
