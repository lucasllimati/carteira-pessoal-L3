/**
 * "Desde a última visita": o que caiu e fechou entre os dois dias. Neste navegador ficam só
 * duas datas (a visita anterior e a de hoje), nada financeiro.
 */
import type { AgendaSources } from "./agenda";
import { sumMoney } from "./decimal";
import { type CurrencyCode, formatDate, formatMoney } from "./format";
import { count } from "./plural";

export const LAST_VISIT = "last-visit";
const DAY = /^\d{4}-\d{2}-\d{2}$/;

/**
 * Guardado: "anterior|atual". No mesmo dia nada muda (recarregar não apaga o resumo); num
 * dia novo, o atual vira o anterior.
 */
export function nextVisit(
  saved: string | null,
  today: string,
): { since: string | null; save: string } {
  const [before = "", current = ""] = (saved ?? "").split("|");
  const valid = (day: string) => (DAY.test(day) && day < today ? day : null);
  if (current === today) return { since: valid(before), save: `${before}|${today}` };
  const since = valid(current);
  return { since, save: `${since ?? ""}|${today}` };
}

type Sources = {
  events: { ticker: string; pay_date: string; amount: string; currency: CurrencyCode }[];
  invoices: AgendaSources["invoices"];
};

/** Uma frase por novidade; vazio = nada mudou. */
export function sinceLastVisit(
  sources: Sources,
  since: string,
  today: string,
  hidden: boolean,
): string[] {
  const lines: string[] = [];
  const paid = sources.events.filter((e) => e.pay_date > since && e.pay_date <= today);
  for (const currency of ["BRL", "USD"] as const) {
    const mine = paid.filter((e) => e.currency === currency);
    if (mine.length === 0) continue;
    const tickers = [...new Set(mine.map((e) => e.ticker))];
    const names = tickers.slice(0, 3).join(", ") + (tickers.length > 3 ? "…" : "");
    const total = formatMoney(sumMoney(mine.map((e) => e.amount)), currency, hidden);
    lines.push(`${count(mine.length, "provento caiu", "proventos caíram")}: ${total} (${names})`);
  }
  for (const invoice of sources.invoices) {
    const { closing } = invoice;
    if (!closing || closing <= since || closing > today || /^-?0\.00$/.test(invoice.total))
      continue;
    const total = formatMoney(invoice.total, invoice.currency, hidden);
    lines.push(
      `Fatura ${invoice.card_name} fechou em ${total}, vence em ${formatDate(invoice.due)}`,
    );
  }
  return lines;
}
