/**
 * As consultas que a API responde uma moeda por vez, pedidas para as duas quando a tela está em
 * "Tudo" (`rate` preenchida) e somadas em reais (`in-reais.ts`). Uma depois da outra: a API
 * monta um relatório por pessoa de cada vez.
 */
import * as api from "./api";
import type { ClassInCurrency } from "./class-key";
import { CLASSES_BY_CURRENCY } from "./classes";
import type { CurrencyCode } from "./format";
import {
  contributionsInReais,
  monthlyGainsInReais,
  snapshotInReais,
  valueHistoryInReais,
} from "./in-reais";
import { whenFree } from "./when-free";

export type { ClassInCurrency } from "./class-key";

async function both<T>(
  currency: CurrencyCode,
  rate: string | null,
  ask: (currency: CurrencyCode) => Promise<T>,
  join: (brl: T, usd: T, rate: string) => T,
): Promise<T> {
  if (rate === null) return whenFree(() => ask(currency));
  const brl = await whenFree(() => ask("BRL"));
  const usd = await whenFree(() => ask("USD"));
  return join(brl, usd, rate);
}

export const valueHistoryIn = (
  currency: CurrencyCode,
  rate: string | null,
  of: ClassInCurrency | null,
  quotes: boolean,
  ticker?: string,
) => {
  const ask = (asked: CurrencyCode) => api.getValueHistory(asked, of, quotes, ticker);
  // Uma classe só existe numa moeda (a API recusa a outra), menos as comuns às duas.
  const only = of && (["BRL", "USD"] as const).filter((c) => hasClass(c, of));
  if (rate !== null && only?.length === 1) {
    const [home] = only;
    return whenFree(() => ask(home)).then((found) =>
      home === "BRL" ? found : valueHistoryInReais({ ...found, points: [] }, found, rate),
    );
  }
  return both(currency, rate, ask, valueHistoryInReais);
};

const hasClass = (currency: CurrencyCode, of: ClassInCurrency) =>
  of.custom_class && of.currency
    ? of.currency === currency
    : CLASSES_BY_CURRENCY[currency].includes(of.asset_class);

export const contributionsIn = (
  currency: CurrencyCode,
  rate: string | null,
  period: number | { since: string } | null,
  quotes: boolean,
) => both(currency, rate, (c) => api.getContributions(c, period, quotes), contributionsInReais);

export const monthlyGainsIn = (currency: CurrencyCode, rate: string | null, months: 12 | 24) =>
  both(currency, rate, (c) => api.getMonthlyGains(c, months), monthlyGainsInReais);

export const snapshotIn = (currency: CurrencyCode, rate: string | null, day: string) =>
  both(currency, rate, (c) => api.getSnapshot(c, day, true), snapshotInReais);

/** Faixa de preço dos ativos: cada uma na moeda do ativo, então aqui só se juntam as listas. */
export async function priceRangesIn(currency: CurrencyCode | null): Promise<api.PriceRanges> {
  const ask = (asked: CurrencyCode) => whenFree(() => api.getPriceRanges(asked, true));
  if (currency !== null) return ask(currency);
  const brl = await ask("BRL");
  return { ...brl, items: [...brl.items, ...(await ask("USD")).items] };
}
