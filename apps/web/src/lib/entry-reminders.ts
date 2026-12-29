/** Lembrete num lançamento: o que rever e quando. */
import type { FinanceTransaction } from "./api";
import { formatDate } from "./format";

export const MAX_REMINDER = 120;
export const MAX_RELATED = 10;
/** Os motivos mais comuns, a um toque. */
export const REASONS = ["Dividir", "Decidir", "Acompanhar", "Importante"];

type Remembered = Pick<FinanceTransaction, "reminder" | "reminder_on">;

/** "Dividir, em 05/01/2027"; vazio sem lembrete. */
export const reminderText = ({ reminder, reminder_on }: Remembered) =>
  reminder === null ? "" : reminder_on ? `${reminder}, em ${formatDate(reminder_on)}` : reminder;

export const isDue = ({ reminder, reminder_on }: Remembered, today: string) =>
  reminder !== null && reminder_on !== null && reminder_on <= today;

export function reminderGroups(items: readonly FinanceTransaction[], today: string) {
  return [
    { title: "Para agora", items: items.filter((i) => isDue(i, today)) },
    {
      title: "Mais adiante",
      items: items.filter((i) => i.reminder_on !== null && !isDue(i, today)),
    },
    { title: "Sem dia marcado", items: items.filter((i) => i.reminder_on === null) },
  ].filter((group) => group.items.length > 0);
}

/** Põe um nome na lista: sem repetir, com a grafia que já estava, e até o limite. */
export function withName(names: readonly string[], raw: string): string[] {
  const name = raw.trim().replace(/\s+/g, " ");
  const same = (a: string) => a.toLocaleLowerCase("pt-BR") === name.toLocaleLowerCase("pt-BR");
  return !name || names.some(same) || names.length >= MAX_RELATED ? [...names] : [...names, name];
}
