/**
 * Quanto custa a carteira por ano (ideia A4): os custos lançados das negociações do ano e
 * a taxa de administração que a pessoa informou, sobre o valor de hoje. Centavos exatos.
 */
import type { AssetProfile, Position, YearCosts } from "./api";
import { fromCents, percentOf, sumMoney, toCents } from "./decimal";
import type { CurrencyCode } from "./format";
import { interest, rateUnits } from "./planning";

export type FundFee = {
  ticker: string;
  value: string;
  /** Ao ano, em %; nula = não informada. */
  pct: string | null;
  /** Quanto dá por ano sobre o valor de hoje. */
  yearly: string | null;
};
export type PortfolioCost = {
  funds: FundFee[];
  trading: string;
  fees: string;
  total: string;
  /** Do valor de hoje da bolsa nessa moeda. */
  pct: string | null;
};

/** Só fundo cobra taxa de administração; outro ativo entra se já tiver uma informada. */
const FUND_CLASSES: readonly string[] = ["etfs", "fiis"];

export function portfolioCost(
  data: { positions: Position[]; trading_costs: YearCosts[] },
  profiles: AssetProfile[],
  currency: CurrencyCode,
  year: number,
): PortfolioCost {
  const feeOf = new Map(profiles.map((item) => [item.ticker, item.annual_fee_pct ?? null]));
  const mine = data.positions.filter((item) => item.currency === currency);
  const valueOf = (item: Position) => item.market_value ?? item.total_cost;
  const funds = mine
    .filter((item) => FUND_CLASSES.includes(item.asset_class) || feeOf.get(item.ticker))
    .map((item): FundFee => {
      const value = valueOf(item);
      const pct = feeOf.get(item.ticker) ?? null;
      const yearly = pct === null ? null : fromCents(interest(toCents(value), rateUnits(pct)));
      return { ticker: item.ticker, value, pct, yearly };
    })
    .sort((a, b) => (toCents(a.value) > toCents(b.value) ? -1 : 1));
  const trading = sumMoney(
    data.trading_costs
      .filter((item) => item.currency === currency && item.year === year)
      .map((item) => item.amount),
  );
  const fees = sumMoney(funds.map((item) => item.yearly ?? "0.00"));
  const total = sumMoney([trading, fees]);
  return { funds, trading, fees, total, pct: percentOf(total, sumMoney(mine.map(valueOf)), 2) };
}
