import type { FinanceTransaction, SourceGroup } from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate } from "@/lib/format";

const LABELS: Record<SourceGroup["kind"], string> = {
  main: "Renda principal (salário e pró-labore)",
  profit: "Lucros da empresa",
  taken: "Resgates",
  other: "Outras entradas",
  yield: "Rendimentos (em geral, reinvestidos)",
};

/** As opções de "foi pago com", separadas pelo tipo do dinheiro. */
export function SourceOptions({
  options,
  groups,
  money,
}: {
  options: FinanceTransaction[];
  groups: SourceGroup[];
  money: (value: string) => string;
}) {
  return groups.map(({ kind, ids }) => (
    <optgroup key={kind} label={LABELS[kind]}>
      {options
        .filter((item) => ids.includes(item.id))
        .map((item) => (
          <option key={item.id} value={item.id}>
            {formatDate(item.posted_on)} · {entryOf(item).name} · {money(item.amount)}
          </option>
        ))}
    </optgroup>
  ));
}
