import { formatMoney } from "@/lib/format";
import type { categoryChanges } from "@/lib/month-close";

/** Quanto cada categoria subiu ou desceu entre dois períodos. */
export function SpendingChanges({
  changes,
  hidden,
}: {
  changes: ReturnType<typeof categoryChanges>;
  hidden: boolean;
}) {
  const money = (value: string) => formatMoney(value, "BRL", hidden);
  return (
    <ul className="bg-surface divide-line divide-y rounded-2xl text-sm">
      {changes.map((item) => (
        <li key={item.key} className="flex flex-wrap justify-between gap-3 px-4 py-2.5">
          <span>
            {item.label}
            <span className="text-muted">
              {" "}
              · {money(item.before)} → {money(item.now)}
            </span>
          </span>
          <span className="tabular-nums">
            {hidden
              ? "•••••"
              : item.diff.startsWith("-")
                ? `▼ ${money(item.diff.slice(1))} a menos`
                : `▲ ${money(item.diff)} a mais`}
          </span>
        </li>
      ))}
    </ul>
  );
}
