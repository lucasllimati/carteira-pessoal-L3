/** Subcategorias prontas: agrupar por categoria e o que já vem marcado. */
import type { StarterItem } from "./api";
import { count } from "./plural";

export type StarterGroup = {
  key: string;
  kind: StarterItem["kind"];
  category: string;
  /** A pessoa ainda não tem a categoria: escolher cria as duas. */
  isNew: boolean;
  items: StarterItem[];
};

export const starterKey = (item: Pick<StarterItem, "kind" | "category" | "name">) =>
  `${item.kind}|${item.category}|${item.name}`;

export function starterGroups(items: readonly StarterItem[]): StarterGroup[] {
  const groups = new Map<string, StarterGroup>();
  for (const item of items) {
    const key = `${item.kind}|${item.category}`;
    const { kind, category } = item;
    const group = groups.get(key) ?? { key, kind, category, isNew: !item.has_category, items: [] };
    group.items.push(item);
    groups.set(key, group);
  }
  return [...groups.values()];
}

/** Marcadas de início: as que faltam em categoria que a pessoa já tem. */
export const preselected = (items: readonly StarterItem[]) =>
  new Set(items.filter((item) => item.has_category && !item.owned).map(starterKey));

export function starterResult({ created, filled }: { created: number; filled: number }): string {
  const made =
    created > 0
      ? `${count(created, "subcategoria criada", "subcategorias criadas")}.`
      : "Nenhuma subcategoria nova.";
  return filled > 0
    ? `${made} ${count(filled, "lançamento ganhou", "lançamentos ganharam")} subcategoria.`
    : made;
}
