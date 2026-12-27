/** No começo do mês, o extrato da B3 do mês que fechou: só para quem já importou um. */
import type { ImportSummary } from "./api";
import { addDays } from "./agenda";
import { formatDate } from "./format";
import type { Reminder } from "./reminders";

const UNTIL_DAY = 10; // o mesmo prazo do aviso no celular

/** O dia local em que o arquivo entrou (`created_at` vem em UTC). */
const localDay = (iso: string) => new Intl.DateTimeFormat("sv-SE").format(new Date(iso));

export function statementReminder(
  imports: readonly ImportSummary[],
  today: string,
): Reminder | null {
  if (Number(today.slice(8)) > UNTIL_DAY) return null;
  const days = imports.filter((i) => i.source.startsWith("b3_")).map((i) => localDay(i.created_at));
  if (days.length === 0) return null;
  const last = days.reduce((a, b) => (a > b ? a : b));
  if (last >= `${today.slice(0, 7)}-01`) return null;
  return {
    id: `statement:${today.slice(0, 7)}`,
    text: `Baixe o extrato de Movimentação da B3 de ${formatDate(last)} a ${formatDate(addDays(today, -1))} e importe`,
    href: "/importar",
  };
}
