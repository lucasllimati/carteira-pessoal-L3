/** Ordem de uma tabela pelo cabeçalho: toque para ordenar, toque de novo para inverter. */
export type SortState<K extends string> = { key: K; down: boolean };

/** Texto começa em A–Z; número e data, do maior para o menor. */
export const nextOrder = <K extends string>(
  now: SortState<K>,
  key: K,
  text = false,
): SortState<K> => (now.key === key ? { key, down: !now.down } : { key, down: !text });

/** Quem não tem o dado (`null`) fica sempre no fim; empate mantém a ordem que veio. */
export function orderRows<T>(
  rows: readonly T[],
  valueOf: (row: T) => string | number | null,
  down: boolean,
): T[] {
  return rows
    .map((row) => ({ row, value: valueOf(row) }))
    .sort((a, b) => {
      if (a.value === null || b.value === null) {
        return Number(a.value === null) - Number(b.value === null);
      }
      const diff =
        typeof a.value === "number" && typeof b.value === "number"
          ? a.value - b.value
          : String(a.value).localeCompare(String(b.value), "pt-BR");
      return down ? -diff : diff;
    })
    .map(({ row }) => row);
}
