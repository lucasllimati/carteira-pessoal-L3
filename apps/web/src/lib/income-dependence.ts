/** De quem dependem os proventos: quanto vem de poucos pagadores, e o que falta se um parar. */
import { divideMoney, percentOf, subtractMoney, sumMoney, toCents } from "./decimal";

type Payer = { ticker: string; last_12_months: string };
export type IncomeDependence = {
  payers: number;
  /** Do maior para o menor, com a parte de cada um ("35.2"). */
  top: { ticker: string; amount: string; pct: string }[];
  /** Quantos ativos, do maior para o menor, já somam metade. */
  half: number;
  topThreePct: string;
  perMonth: string;
  /** A média por mês se o maior pagador parar. */
  withoutTop: string;
};

const SHOWN = 5;

/** `null` com menos de dois pagadores: não há o que comparar. */
export function incomeDependence(tickers: readonly Payer[]): IncomeDependence | null {
  const paid = tickers
    .filter((item) => toCents(item.last_12_months) > BigInt(0))
    .sort((a, b) => (toCents(b.last_12_months) > toCents(a.last_12_months) ? 1 : -1));
  if (paid.length < 2) return null;
  const amounts = paid.map((item) => item.last_12_months);
  const total = sumMoney(amounts);
  const share = (value: string) => percentOf(value, total) ?? "0.0";
  let half = 0;
  let sum = BigInt(0);
  while (sum * BigInt(2) < toCents(total)) sum += toCents(amounts[half++]);
  return {
    payers: paid.length,
    top: paid.slice(0, SHOWN).map((item) => ({
      ticker: item.ticker,
      amount: item.last_12_months,
      pct: share(item.last_12_months),
    })),
    half,
    topThreePct: share(sumMoney(amounts.slice(0, 3))),
    perMonth: divideMoney(total, 12),
    withoutTop: divideMoney(subtractMoney(total, amounts[0]), 12),
  };
}
