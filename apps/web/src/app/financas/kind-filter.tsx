import { CHIP } from "@/components/ui";
import { type KindFilter, kindOptions } from "@/lib/account-kinds";
import type { FinanceAccount } from "@/lib/api";

/** Filtro das contas por tipo; some quando só há um. */
export function KindChips({
  accounts,
  value,
  onChange,
}: {
  accounts: Pick<FinanceAccount, "kind">[];
  value: KindFilter;
  onChange: (kind: KindFilter) => void;
}) {
  const options = kindOptions(accounts);
  if (options.length === 0) return null;
  return (
    <div role="group" aria-label="Tipo de conta" className="flex flex-wrap gap-2 text-sm">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={value === option.value}
          onClick={() => onChange(option.value)}
          className={CHIP}
        >
          {option.label} ({option.count})
        </button>
      ))}
    </div>
  );
}
