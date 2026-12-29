/** A receber: quando cobrar, quanto cada pessoa deve e a mensagem pronta. Só texto decimal. */
import { addDays } from "./agenda";
import type { Receivable, ReceivableInput } from "./api";
import { daysBetween } from "./day-count";
import { sumMoney } from "./decimal";
import { entryOf } from "./entry-name";
import { type CurrencyCode, formatDate, formatMoney, toChartNumber } from "./format";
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

/** O lembrete como está, pronto para gravar com uma mudança só. */
export const inputOf = (item: Receivable, change: Partial<ReceivableInput>): ReceivableInput => ({
  who: item.who ?? "",
  note: item.note,
  amount: item.expense ? null : item.amount,
  remind_on: item.remind_on ?? "",
  monthly: item.monthly,
  details: item.details,
  lent_on: item.lent_on,
  due_on: item.due_on,
  ...change,
});

/** "Combinou pagar até 10/01/2027", ou que o prazo passou; `null` sem prazo. */
export function dueText(dueOn: string | null, today: string): string | null {
  if (dueOn === null) return null;
  const day = formatDate(dueOn);
  return dueOn < today ? `O combinado era até ${day}` : `Combinou pagar até ${day}`;
}

/** O motivo: o que a pessoa escreveu ou o nome do gasto dividido. */
export const reasonOf = (item: Receivable): string | null =>
  item.note ?? (item.expense ? entryOf(item.expense).name : null);

type Owed = Pick<Receivable, "who" | "amount" | "currency">;

export function totalsByCurrency(
  items: readonly Pick<Owed, "amount" | "currency">[],
): { currency: CurrencyCode; total: string }[] {
  return [...new Set(items.map((item) => item.currency))].sort().map((currency) => ({
    currency,
    total: sumMoney(items.filter((i) => i.currency === currency).map((i) => i.amount)),
  }));
}

/** Quanto cada pessoa deve, de quem deve mais para quem deve menos. */
export function byPerson(items: readonly Owed[]) {
  const groups = new Map<string, { who: string; items: Owed[] }>();
  for (const item of items) {
    const who = item.who ?? "Falta dizer quem";
    const key = who.toLocaleLowerCase("pt-BR");
    const group = groups.get(key) ?? { who, items: [] };
    group.items.push(item);
    groups.set(key, group);
  }
  return [...groups.values()]
    .map((group) => ({
      who: group.who,
      totals: totalsByCurrency(group.items),
      brl: sumMoney(group.items.filter((i) => i.currency === "BRL").map((i) => i.amount)),
    }))
    .sort((a, b) => toChartNumber(b.brl) - toChartNumber(a.brl));
}

/** Desde quando falta o mais antigo; `null` sem nada em aberto. */
export const owedSince = (items: Receivable[]): string | null =>
  items
    .map((item) => item.since)
    .sort()
    .at(0) ?? null;

/** "12 dias", "3 meses". */
export function waitText(since: string, today: string): string {
  const days = Math.max(daysBetween(since, today), 0);
  if (days === 0) return "menos de 1 dia";
  return days < 60 ? count(days, "dia", "dias") : count(Math.floor(days / 30), "mês", "meses");
}

/** A mensagem para a pessoa copiar e mandar: o app não envia nada. */
export function chargeMessage(item: Receivable): string {
  const reason = reasonOf(item);
  const hello = item.who ? `Oi, ${item.who}!` : "Oi!";
  const about = reason ? ` (${reason})` : "";
  return `${hello} Passando para lembrar: ficou ${formatMoney(item.amount, item.currency, false)} para me devolver${about}. Pode mandar por Pix quando der? Valeu!`;
}
