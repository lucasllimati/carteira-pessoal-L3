/** A receber: quando cobrar, quanto cada pessoa deve e a mensagem pronta. Só texto decimal. */
import { addDays } from "./agenda";
import type { Receivable } from "./api";
import { daysBetween } from "./day-count";
import { sumMoney } from "./decimal";
import { entryOf } from "./entry-name";
import { type CurrencyCode, formatDate, formatMoney } from "./format";
import { count } from "./plural";

/** Quando cobrar, em palavras; `due` no dia e depois dele. */
export function remindText(remindOn: string | null, today: string) {
  if (remindOn === null) return { text: "Sem lembrete", due: false };
  const days = daysBetween(today, remindOn);
  const text =
    days < 0
      ? `Era para cobrar em ${formatDate(remindOn)}`
      : days === 0
        ? "Cobrar hoje"
        : days === 1
          ? "Cobrar amanhã"
          : `Cobrar em ${formatDate(remindOn)} (${count(days, "dia", "dias")})`;
  return { text, due: days <= 0 };
}

/** Um mês depois do dia, sem pular o mês curto (31/01 → 28/02). */
function nextMonth(iso: string): string {
  const [year, month, day] = iso.split("-").map(Number);
  const last = new Date(Date.UTC(year, month + 1, 0)).getUTCDate();
  return new Date(Date.UTC(year, month, Math.min(day, last))).toISOString().slice(0, 10);
}

/** "Lembrar de novo": sempre a partir de hoje. */
export const LATER: { label: string; from: (today: string) => string }[] = [
  { label: "Em 3 dias", from: (today) => addDays(today, 3) },
  { label: "Em 1 semana", from: (today) => addDays(today, 7) },
  { label: "Em 1 mês", from: nextMonth },
];

/** O motivo: o que a pessoa escreveu ou o nome do gasto dividido. */
export const reasonOf = (item: Receivable): string | null =>
  item.note ?? (item.expense ? entryOf(item.expense).name : null);

export function totalsByCurrency(items: Receivable[]): { currency: CurrencyCode; total: string }[] {
  return [...new Set(items.map((item) => item.currency))].sort().map((currency) => ({
    currency,
    total: sumMoney(items.filter((i) => i.currency === currency).map((i) => i.amount)),
  }));
}

/** Quem aparece mais de uma vez, com o total: o resto a lista já diz. */
export function repeatedPeople(items: Receivable[]) {
  const groups = new Map<string, { who: string; items: Receivable[] }>();
  for (const item of items) {
    if (item.who === null) continue;
    const key = item.who.toLocaleLowerCase("pt-BR");
    const group = groups.get(key) ?? { who: item.who, items: [] };
    group.items.push(item);
    groups.set(key, group);
  }
  return [...groups.values()]
    .filter((group) => group.items.length > 1)
    .map((group) => ({
      who: group.who,
      count: group.items.length,
      totals: totalsByCurrency(group.items),
    }));
}

/** A mensagem para a pessoa copiar e mandar: o app não envia nada. */
export function chargeMessage(item: Receivable): string {
  const reason = reasonOf(item);
  const hello = item.who ? `Oi, ${item.who}!` : "Oi!";
  const about = reason ? ` (${reason})` : "";
  return `${hello} Passando para lembrar: ficou ${formatMoney(item.amount, item.currency, false)} para me devolver${about}. Pode mandar por Pix quando der? Valeu!`;
}
