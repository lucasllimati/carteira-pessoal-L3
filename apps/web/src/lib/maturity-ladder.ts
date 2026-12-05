/** "Quando o dinheiro volta": renda fixa por prazo de vencimento, pelo último saldo. */
import { addDays } from "./agenda";
import type { Holding } from "./api";
import { fromCents, toCents } from "./decimal";
import type { CurrencyCode } from "./format";

export const LADDER_LABEL = {
  overdue: "Já venceu",
  month: "Em até 30 dias",
  quarter: "De 31 a 90 dias",
  year: "De 91 dias a 1 ano",
  later: "Depois de 1 ano",
  unknown: "Sem vencimento informado",
} as const;

export type LadderKey = keyof typeof LADDER_LABEL;
export type LadderRow = { key: LadderKey; total: string; count: number };
export type Ladder = { currency: CurrencyCode; rows: LadderRow[] };

// Só destas se espera um vencimento; o resto sem data não entra.
const EXPECTS_DATE = new Set(["renda_fixa", "tesouro"]);

function bucket(date: string | null, today: string): LadderKey {
  if (date === null) return "unknown";
  if (date < today) return "overdue";
  if (date <= addDays(today, 30)) return "month";
  if (date <= addDays(today, 90)) return "quarter";
  return date <= addDays(today, 365) ? "year" : "later";
}

/** Uma escada por moeda em que ao menos um investimento tem vencimento. */
export function maturityLadder(holdings: Holding[], today: string): Ladder[] {
  const open = holdings.filter(
    (h) =>
      !h.closed &&
      toCents(h.current_value) > 0 &&
      (h.maturity_date !== null || EXPECTS_DATE.has(h.asset_class)),
  );
  const currencies = [
    ...new Set(open.filter((h) => h.maturity_date !== null).map((h) => h.currency)),
  ].sort();
  return currencies.map((currency) => {
    const mine = open.filter((h) => h.currency === currency);
    const rows = (Object.keys(LADDER_LABEL) as LadderKey[]).flatMap((key) => {
      const found = mine.filter((h) => bucket(h.maturity_date, today) === key);
      if (found.length === 0) return [];
      const total = found.reduce((sum, h) => sum + toCents(h.current_value), BigInt(0));
      return { key, total: fromCents(total), count: found.length };
    });
    return { currency, rows };
  });
}
