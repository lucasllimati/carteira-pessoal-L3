/** Calendário de proventos: o dia do pagamento e a data com, do que já caiu e do que vem. */
import type { AssetPublicHistory, IncomeAnnounced, IncomeEventItem } from "./api";
import type { CurrencyCode } from "./format";

export type CalendarItem = {
  key: string;
  day: string;
  ticker: string;
  /** `pay`: cai na conta; `com`: último dia para ter o ativo e receber; `ex`: o dia seguinte. */
  what: "pay" | "com" | "ex";
  amount: string | null;
  currency: CurrencyCode;
  /** O valor ainda pode mudar. */
  estimated: boolean;
  /** Só acompanhado: o valor é por cota. */
  followed?: boolean;
};

export function calendarItems(
  events: readonly IncomeEventItem[],
  announced: readonly IncomeAnnounced[],
): CalendarItem[] {
  return [
    ...events.map((e): CalendarItem => ({
      key: e.id,
      day: e.pay_date,
      ticker: e.ticker,
      what: "pay",
      amount: e.amount,
      currency: e.currency,
      estimated: e.source === "auto",
    })),
    ...announced.flatMap((a, i): CalendarItem[] => {
      const item = {
        ticker: a.ticker,
        amount: a.amount,
        currency: "BRL" as const,
        estimated: true,
      };
      return [
        { ...item, key: `com-${i}`, day: a.com_date, what: "com" },
        { ...item, key: `pay-${i}`, day: a.pay_date, what: "pay" },
      ];
    }),
  ];
}

/** Dos acompanhados só se conhece a data-ex e o valor por cota, do histórico público. */
export const followedItems = (histories: readonly AssetPublicHistory[]): CalendarItem[] =>
  histories.flatMap((history) =>
    history.dividends.map((paid): CalendarItem => ({
      key: `${history.ticker}-${paid.ex_date}`,
      day: paid.ex_date,
      ticker: history.ticker,
      what: "ex",
      amount: paid.per_share,
      currency: history.currency,
      estimated: false,
      followed: true,
    })),
  );

export const addMonths = (month: string, step: number): string => {
  const index = Number(month.slice(0, 4)) * 12 + Number(month.slice(5, 7)) - 1 + step;
  return `${Math.floor(index / 12)}-${String((index % 12) + 1).padStart(2, "0")}`;
};

/** As semanas do mês, de domingo a sábado; `null` = fora do mês. */
export function monthWeeks(month: string): (string | null)[][] {
  const [year, number] = month.split("-").map(Number);
  const blank = new Date(Date.UTC(year, number - 1, 1)).getUTCDay();
  const size = new Date(Date.UTC(year, number, 0)).getUTCDate();
  const days = [
    ...Array.from({ length: blank }, () => null),
    ...Array.from({ length: size }, (_, i) => `${month}-${String(i + 1).padStart(2, "0")}`),
  ];
  while (days.length % 7 > 0) days.push(null);
  return Array.from({ length: days.length / 7 }, (_, i) => days.slice(i * 7, i * 7 + 7));
}
