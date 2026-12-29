/** Investimentos e banco: o que ainda espera o OK e a situação de cada provento. */
import type { InvestmentMatches } from "./api";

/** Os lançamentos com par ainda não conferidos; o DARF em aberto espera mesmo conferido. */
export function waiting(data: InvestmentMatches): string[] {
  const ids = [
    ...data.incomes.flatMap((i) => (i.entry && !i.entry.reconciled ? [i.entry.id] : [])),
    ...data.darfs.flatMap((d) =>
      d.entry && (!d.entry.reconciled || d.paid_on === null) ? [d.entry.id] : [],
    ),
  ];
  return [...new Set(ids)];
}

export type Status = "confirmed" | "found" | "waiting" | "missing";

/** Sem lançamento até 5 dias depois do pagamento: não apareceu nas contas do app. */
export function statusOf(
  entry: { reconciled: boolean } | null,
  day: string,
  today: string,
): Status {
  if (entry) return entry.reconciled ? "confirmed" : "found";
  const limit = new Date(`${day}T12:00:00Z`);
  limit.setUTCDate(limit.getUTCDate() + 5);
  return limit.toISOString().slice(0, 10) >= today ? "waiting" : "missing";
}

export const STATUS_TEXT: Record<Status, string> = {
  confirmed: "Conferido no banco",
  found: "Achado no banco",
  waiting: "Ainda pode cair",
  missing: "Não apareceu nas suas contas",
};
