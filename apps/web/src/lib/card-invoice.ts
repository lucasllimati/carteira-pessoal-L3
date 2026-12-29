/** Em que fatura cai uma compra no cartão (a mesma regra de `domain/finance/cards.py`). */
import type { FinanceAccount, FinanceTransaction } from "./api";
import { shiftMonth } from "./finance";
import { formatMonthLong } from "./format";

export type CardDays = { closing_day: number; due_day: number };
/** A fatura do dia do fechamento, a de antes ou a de depois. */
export type InvoiceShift = "-1" | "0" | "1";

/** Até quantos dias do fechamento a compra pode ter caído na fatura vizinha. */
const NEAR = 5;
const DAY = 86_400_000;

export function daysOf(account: {
  closing_day: number | null;
  due_day: number | null;
}): CardDays | null {
  const { closing_day, due_day } = account;
  return closing_day && due_day ? { closing_day, due_day } : null;
}

/** O dia do fechamento naquele mês; se o mês não tem esse dia, o último. */
function closingIn(month: string, day: number): string {
  const [year, number] = month.split("-").map(Number);
  const last = new Date(Date.UTC(year, number, 0)).getUTCDate();
  return `${month}-${String(Math.min(day, last)).padStart(2, "0")}`;
}

/** Do dia do fechamento em diante, a compra vai para a fatura seguinte. */
function closingOf(posted: string, days: CardDays): string {
  const month = posted.slice(0, 7);
  const closing = closingIn(month, days.closing_day);
  return posted < closing ? closing : closingIn(shiftMonth(month, 1), days.closing_day);
}

/** O mês (AAAA-MM) em que vence a fatura do dia do fechamento. */
export function invoiceMonth(posted: string, days: CardDays): string {
  const month = closingOf(posted, days).slice(0, 7);
  return days.due_day > days.closing_day ? month : shiftMonth(month, 1);
}

const between = (from: string, to: string) => (Date.parse(to) - Date.parse(from)) / DAY;

/** Perto do fechamento, para que lado a compra pode ter ido; longe dele, `null`. */
export function mayShift(posted: string, days: CardDays): "-1" | "1" | null {
  const closing = closingOf(posted, days);
  if (between(posted, closing) <= NEAR) return "1";
  const before = closingIn(shiftMonth(closing.slice(0, 7), -1), days.closing_day);
  return between(before, posted) <= NEAR ? "-1" : null;
}

/** O que a pessoa escolheu, a partir do mês que a API diz ("AAAA-MM-DD"). */
export function shiftOf(posted: string, invoice: string | null, days: CardDays): InvoiceShift {
  if (invoice === null) return "0";
  const own = invoiceMonth(posted, days);
  const month = invoice.slice(0, 7);
  return month === shiftMonth(own, 1) ? "1" : month === shiftMonth(own, -1) ? "-1" : "0";
}

/** Onde o lançamento está: a conta ou, no cartão, também a fatura. */
export function placeOf(
  item: Pick<FinanceTransaction, "account_id" | "invoice" | "posted_on">,
  accounts: FinanceAccount[],
): string | null {
  const account = accounts.find((a) => a.id === item.account_id);
  if (!account) return null;
  const days = account.kind === "credit_card" ? daysOf(account) : null;
  // `invoice` só vem quando a pessoa trocou de fatura; sem ele, vale o dia da compra.
  const month = item.invoice ?? (days && invoiceMonth(item.posted_on, days));
  return month ? `${account.name}, fatura de ${formatMonthLong(month.slice(0, 7))}` : account.name;
}
