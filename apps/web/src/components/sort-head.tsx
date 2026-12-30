import { nextOrder, type SortState } from "@/lib/table-sort";

/** Cabeçalho que ordena a tabela. `text`: a coluna é de nomes, e começa em A–Z. */
export function SortHead<K extends string>({
  column,
  label,
  sort,
  onSort,
  text = false,
  className = "",
}: {
  column: K;
  label: string;
  sort: SortState<K>;
  onSort: (next: SortState<K>) => void;
  text?: boolean;
  className?: string;
}) {
  const on = sort.key === column;
  return (
    <th
      scope="col"
      aria-sort={on ? (sort.down ? "descending" : "ascending") : undefined}
      className={`font-medium ${className}`}
    >
      <button
        type="button"
        onClick={() => onSort(nextOrder(sort, column, text))}
        className={`focus-visible:outline-brand hover:text-ink inline-flex min-h-9 items-center gap-1 whitespace-nowrap focus-visible:outline-2 ${
          on ? "text-ink font-semibold" : ""
        }`}
      >
        {label}
        <span aria-hidden="true" className={on ? "" : "invisible"}>
          {on && !sort.down ? "↑" : "↓"}
        </span>
      </button>
    </th>
  );
}
