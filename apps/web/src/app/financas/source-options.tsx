import type { FinanceTransaction } from "@/lib/api";
import { entryOf } from "@/lib/entry-name";
import { formatDate } from "@/lib/format";

/** As opções de "foi pago com": os resgates e as rendas, em dois grupos. */
export function SourceOptions({
  options,
  withdrawals,
  money,
}: {
  options: FinanceTransaction[];
  /** Dos `options`, os que são resgate. */
  withdrawals: string[];
  money: (value: string) => string;
}) {
  return [
    { label: "Resgates", items: options.filter((item) => withdrawals.includes(item.id)) },
    { label: "Rendas", items: options.filter((item) => !withdrawals.includes(item.id)) },
  ]
    .filter((group) => group.items.length > 0)
    .map((group) => (
      <optgroup key={group.label} label={group.label}>
        {group.items.map((item) => (
          <option key={item.id} value={item.id}>
            {formatDate(item.posted_on)} · {entryOf(item).name} · {money(item.amount)}
          </option>
        ))}
      </optgroup>
    ));
}
