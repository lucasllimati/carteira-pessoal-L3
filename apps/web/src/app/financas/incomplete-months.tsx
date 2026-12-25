import type { IncompleteMonth } from "@/lib/api";
import { formatMonth } from "@/lib/format";
import { count } from "@/lib/plural";

const SHOWN = 3;

/** "set/26, out/26 e nov/26"; com mais de três, os mais recentes e quantos sobram. */
export function monthsText(months: IncompleteMonth[]): string {
  const names = months.slice(-SHOWN).map((m) => formatMonth(m.month));
  const rest = months.length - names.length;
  if (rest > 0) return `${names.join(", ")} e mais ${count(rest, "mês", "meses")}`;
  if (names.length === 1) return names[0];
  return `${names.slice(0, -1).join(", ")} e ${names[names.length - 1]}`;
}

/**
 * Aviso ao lado das médias: os meses em que pode faltar extrato e de que contas. A conta das
 * médias não muda; a pessoa importa o que falta ou arquiva a conta que não usa mais.
 */
export function IncompleteMonths({ months }: { months: IncompleteMonth[] }) {
  if (months.length === 0) return null;
  const accounts = [...new Set(months.flatMap((m) => m.accounts))];
  return (
    <p className="bg-warn-bg text-warn-ink rounded-xl p-3 text-sm">
      Pode faltar extrato em {monthsText(months)} ({accounts.join(", ")}). Esses meses entram nas
      médias e podem distorcê-las. Importe o que falta ou arquive a conta que não usa mais.
    </p>
  );
}
