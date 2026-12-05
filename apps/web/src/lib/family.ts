/**
 * Visão da família (ADR 0018): arruma o que a carteira compartilhada traz para a tela.
 * Os valores chegam prontos da API; aqui só se escolhe e ordena, sem conta em `number`.
 */
import { percentOf, sumMoney, toCents } from "./decimal";
import type { CurrencyCode } from "./format";

type PositionLike = { currency: CurrencyCode; total_cost: string; market_value: string | null };

/** As posições de uma moeda com o valor a mostrar (mercado ou custo), da maior à menor. */
export function positionRows<T extends PositionLike>(positions: T[], currency: CurrencyCode) {
  return positions
    .filter((p) => p.currency === currency)
    .map((p) => ({ ...p, value: p.market_value ?? p.total_cost, quoted: p.market_value !== null }))
    .sort((a, b) => {
      const diff = toCents(b.value) - toCents(a.value);
      return diff > 0 ? 1 : diff < 0 ? -1 : 0;
    });
}

type Currencied = { currency: CurrencyCode };

export function shareCurrencies(data: {
  positions: Currencied[];
  holdings: Currencied[];
  income: Currencied[];
}): CurrencyCode[] {
  const all = [...data.positions, ...data.holdings, ...data.income].map((item) => item.currency);
  return [...new Set(all)].sort();
}

/** Os 12 meses de proventos que terminam em `current` (a API traz também os futuros). */
export function receivedMonths<T extends Currencied & { month: string }>(
  months: T[],
  currency: CurrencyCode,
  current: string,
): T[] {
  return months.filter((m) => m.currency === currency && m.month <= current).slice(-12);
}

/** Quanto de uma moeda está em cada classe, da maior fatia à menor. */
export function classShares<C extends string>(rows: { asset_class: C; value: string }[]) {
  const total = sumMoney(rows.map((r) => r.value));
  return [...new Set(rows.map((r) => r.asset_class))]
    .map((assetClass) => {
      const value = sumMoney(rows.filter((r) => r.asset_class === assetClass).map((r) => r.value));
      return { assetClass, value, share: percentOf(value, total) ?? "0.0" };
    })
    .sort((a, b) => Number(toCents(b.value) - toCents(a.value)));
}
