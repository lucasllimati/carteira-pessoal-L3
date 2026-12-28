/** O gasto por categoria e, dentro dela, por subcategoria, para o gráfico que se explora. */
import type { SpendingHistory, SubcategorySpending } from "./api";
import { percentOf, subtractMoney, sumMoney, toCents } from "./decimal";

const ZERO = BigInt(0);
/** Uma cor por fatia: as menores viram "Outras". */
const MAX_SLICES = 7;

export type SpendPart = {
  key: string;
  label: string;
  total: string;
  /** 0 a 100, duas casas, como a tela mostra. */
  percent: number;
  /** Fica na fatia "Outras" da rosca; na lista aparece como as outras. */
  folded: boolean;
};

function parts(rows: { key: string; label: string; total: string }[]) {
  const kept = rows
    .filter((row) => toCents(row.total) > ZERO)
    .sort((a, b) => (toCents(a.total) < toCents(b.total) ? 1 : -1));
  const total = sumMoney(kept.map((row) => row.total));
  // Com uma a mais só, "Outras 1" não diria nada.
  const limit = kept.length > MAX_SLICES + 1 ? MAX_SLICES : kept.length;
  return {
    total,
    parts: kept.map((row, index): SpendPart => ({
      ...row,
      percent: Number(percentOf(row.total, total, 2) ?? "0"),
      folded: index >= limit,
    })),
  };
}

export type Spend = ReturnType<typeof parts>;

/** Todas as categorias, no último mês da série ou nos 12. */
export function spendByCategory(
  rows: SpendingHistory["rows"],
  period: "month" | "year",
  name: (id: string | null) => string,
): Spend {
  return parts(
    rows.map((row) => ({
      key: row.category_id ?? "none",
      label: name(row.category_id),
      total: period === "year" ? row.total : (row.values.at(-1) ?? "0.00"),
    })),
  );
}

/** Dentro de uma categoria; o que não diz a subcategoria aparece como tal, para fechar a soma. */
export function spendBySubcategory(
  rows: readonly SubcategorySpending[],
  category: string,
  total: string,
  names: ReadonlyMap<string, string>,
): Spend {
  const mine = rows
    .filter((row) => row.category_id === category && names.has(row.subcategory_id))
    .map((row) => ({
      key: row.subcategory_id,
      label: names.get(row.subcategory_id) ?? "",
      total: row.total,
    }));
  const rest = subtractMoney(total, sumMoney(mine.map((row) => row.total)));
  return parts([...mine, { key: "none", label: "Sem subcategoria", total: rest }]);
}

/** As fatias da rosca: as maiores e, juntas, as outras. */
export function slicesOf({ parts: all, total }: Spend) {
  const folded = all.filter((part) => part.folded);
  const shown = all.filter((part) => !part.folded);
  if (folded.length === 0) return shown;
  const sum = sumMoney(folded.map((part) => part.total));
  return [
    ...shown,
    {
      key: "rest",
      label: `Outras ${folded.length}`,
      total: sum,
      percent: Number(percentOf(sum, total, 2) ?? "0"),
      folded: true,
    },
  ];
}
