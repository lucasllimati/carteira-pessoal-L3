/**
 * Compras e vendas por tipo de ativo e o ano contra o anterior. Somas em centavos (`decimal.ts`);
 * a compra vale o que saiu (com custos), a venda o que entrou.
 */
import type { MonthFlow, TradeItem, TradeSide } from "./api";
import { type Classed, type ClassKey, classKey, classNameOf } from "./class-key";
import { convertMoney, sumMoney, toCents } from "./decimal";
import { shiftMonth } from "./finance";
import type { CurrencyCode } from "./format";

/** O ativo que já saiu da carteira: a classe dele não vem mais com as posições. */
export const SOLD_KEY = "vendidos";

export type Moved = { month: string; day: string; side: TradeSide; amount: string; key: ClassKey };
export type TradeKind = { key: ClassKey; name: string; item: Classed | null };

/** Os lançamentos da moeda da tela, cada um com o tipo; em "Tudo", o dólar entra em reais. */
export function movedIn(
  trades: TradeItem[],
  positions: (Classed & { ticker: string; currency: CurrencyCode })[],
  currency: CurrencyCode,
  rate: string | null,
): Moved[] {
  const held = new Map(positions.map((p) => [`${p.ticker} ${p.currency}`, classKey(p)]));
  return trades
    .filter((t) => rate !== null || t.currency === currency)
    .map((t) => ({
      month: t.trade_date.slice(0, 7),
      day: t.trade_date,
      side: t.side,
      amount: rate !== null && t.currency === "USD" ? convertMoney(t.total, rate) : t.total,
      key: held.get(`${t.ticker} ${t.currency}`) ?? SOLD_KEY,
    }));
}

/** Os tipos que se moveram, do maior para o menor; os ativos já vendidos por último. */
export function kindsOf(moved: Moved[], positions: Classed[]): TradeKind[] {
  const items = new Map(positions.map((p) => [classKey(p), p]));
  const total = (key: ClassKey) =>
    toCents(sumMoney(moved.filter((m) => m.key === key).map((m) => m.amount)));
  return [...new Set(moved.map((m) => m.key))]
    .map((key) => {
      const item = items.get(key) ?? null;
      return { key, item, name: item ? classNameOf(item) : "Ativos que já saíram" };
    })
    .sort((a, b) =>
      a.item === null || b.item === null
        ? Number(a.item === null) - Number(b.item === null)
        : Number(total(b.key) - total(a.key)),
    );
}

/** Os meses do gráfico, só com um tipo e um lado (no formato de `flowColumns`). */
export function flowsOfKind(
  months: MonthFlow[],
  moved: Moved[],
  key: ClassKey,
  side: TradeSide,
): MonthFlow[] {
  return months.map((m) => ({
    ...m,
    bought: sumMoney(
      moved
        .filter((t) => t.month === m.month && t.key === key && t.side === side)
        .map((t) => t.amount),
    ),
    sold: "0.00",
  }));
}

export type YearPair = {
  year: number;
  months: { month: string; now: string; before: string; future: boolean }[];
  /** Até hoje, nos dois anos: comparar meio ano com um ano inteiro enganaria. */
  now: { bought: string; sold: string };
  before: { bought: string; sold: string };
};

export function yearPair(moved: Moved[], side: TradeSide, today: string): YearPair {
  const year = Number(today.slice(0, 4));
  const lastYearDay = `${year - 1}${today.slice(4)}`;
  const sum = (from: string, until: string, which: TradeSide) =>
    sumMoney(
      moved.filter((t) => t.side === which && t.day >= from && t.day <= until).map((t) => t.amount),
    );
  const months = Array.from({ length: 12 }, (_, i) => shiftMonth(`${year}-01`, i));
  const inMonth = (month: string) =>
    sumMoney(moved.filter((t) => t.side === side && t.month === month).map((t) => t.amount));
  const both = (from: string, until: string) => ({
    bought: sum(from, until, "buy"),
    sold: sum(from, until, "sell"),
  });
  return {
    year,
    months: months.map((month) => ({
      month,
      now: inMonth(month),
      before: inMonth(shiftMonth(month, -12)),
      future: month > today.slice(0, 7),
    })),
    now: both(`${year}-01-01`, today),
    before: both(`${year - 1}-01-01`, lastYearDay),
  };
}
