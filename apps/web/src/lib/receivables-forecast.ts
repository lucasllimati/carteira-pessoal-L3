/** O saldo esperado se cada pessoa pagar no dia marcado para cobrar. Contas em centavos. */
import type { CashAhead, Receivable } from "./api";
import { daysBetween } from "./day-count";
import { fromCents, sumMoney, toCents } from "./decimal";
import { reasonOf } from "./receivables";

/** O teto da API. */
export const MAX_DAYS = 180;
const MIN_DAYS = 45;

export type ExpectedPayment = { key: string; who: string; reason: string | null; amount: string };
export type ForecastDay = {
  day: string;
  /** Sem contar com ninguém. */
  without: string;
  /** Com tudo o que foi combinado até o dia. */
  expected: string;
  payments: ExpectedPayment[];
};
export type ReceivablesForecast = {
  days: ForecastDay[];
  /** O dia do último pagamento esperado. */
  last: ForecastDay;
  total: string;
  /** Quantos já passaram do dia de cobrar: contam como pagos hoje. */
  overdue: number;
  /** O que não entra: sem dia marcado, em dólar ou além do período. */
  left: number;
};

/** Até quando olhar: o último dia de cobrar, com uma semana de folga. */
export function horizon(items: readonly Receivable[], today: string): number {
  const far = items.map((i) => (i.remind_on ? daysBetween(today, i.remind_on) + 7 : 0));
  return Math.min(Math.max(MIN_DAYS, ...far), MAX_DAYS);
}

/** O mesmo dia, `months` meses depois, sem pular o mês curto (31/01 → 28/02 → 31/03). */
function monthsAfter(iso: string, months: number): string {
  const [year, month, day] = iso.split("-").map(Number);
  const last = new Date(Date.UTC(year, month + months, 0)).getUTCDate();
  return new Date(Date.UTC(year, month - 1 + months, Math.min(day, last)))
    .toISOString()
    .slice(0, 10);
}

/** `null` quando não há pagamento com dia marcado dentro do período. */
export function receivablesForecast(
  items: readonly Receivable[],
  ahead: CashAhead,
  today: string,
): ReceivablesForecast | null {
  const end = ahead.days.at(-1)?.day ?? today;
  const byDay = new Map<string, ExpectedPayment[]>();
  let overdue = 0;
  let left = 0;
  for (const item of items) {
    if (item.remind_on === null || item.currency !== "BRL" || item.remind_on > end) {
      left += 1;
      continue;
    }
    if (item.remind_on < today) overdue += 1;
    for (let n = 0; ; n += 1) {
      const on = monthsAfter(item.remind_on, n);
      if (on > end) break;
      // O de todo mês que atrasou conta uma vez hoje; as próximas, nos seus dias.
      if (n > 0 && on <= today) continue;
      const day = on < today ? today : on;
      byDay.set(day, [
        ...(byDay.get(day) ?? []),
        {
          key: `${item.id ?? item.expense?.id ?? ""}-${n}`,
          who: item.who ?? "Falta dizer quem",
          reason: reasonOf(item),
          amount: item.amount,
        },
      ]);
      if (!item.monthly) break;
    }
  }
  let received = BigInt(0);
  const known = new Map(ahead.days.map((d) => [d.day, d.balance]));
  // O saldo de hoje vale enquanto a previsão não começa.
  const all = known.has(today) ? [...known.keys()] : [today, ...known.keys()];
  const days = all.map((day) => {
    const payments = byDay.get(day) ?? [];
    received += toCents(sumMoney(payments.map((p) => p.amount)));
    const without = known.get(day) ?? ahead.start;
    return { day, without, expected: fromCents(toCents(without) + received), payments };
  });
  const last = days.filter((d) => d.payments.length > 0).at(-1);
  if (!last) return null;
  return { days, last, total: fromCents(received), overdue, left };
}

/** O primeiro dia em que o dinheiro falta mesmo com todos pagando em dia. */
export const shortDay = (forecast: ReceivablesForecast): ForecastDay | null =>
  forecast.days.find((d) => d.expected.startsWith("-")) ?? null;

/** O primeiro dia em que faltaria sem esses pagamentos. */
export const shortWithout = (forecast: ReceivablesForecast): ForecastDay | null =>
  forecast.days.find((d) => d.without.startsWith("-")) ?? null;
