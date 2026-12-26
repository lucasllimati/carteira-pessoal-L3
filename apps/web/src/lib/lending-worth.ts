/**
 * "Vale a pena alugar?": quanto o aluguel de cada ação rendeu em 12 meses, a taxa e o que
 * isso é do valor que a pessoa tem dela hoje, mais os reembolsos de proventos recebidos.
 */
import { addDays } from "./agenda";
import type { IncomeEventItem, LendingSettlement, Position } from "./api";
import { percentOf, sumMoney, toCents } from "./decimal";
import { lendingByTicker } from "./lending-summary";

export type LendingWorth = {
  ticker: string;
  contracts: number;
  net: string;
  /** Menor e maior taxa dos contratos, como na nota ("0.50"). */
  rates: { low: string; high: string };
  /** Líquido sobre o valor de hoje da posição, em %; `null` sem a posição. */
  yieldPct: string | null;
  /** Dividendos e JCP que voltaram como reembolso no período. */
  reimbursed: string;
};

export function lendingWorth(
  settlements: LendingSettlement[],
  positions: readonly Position[],
  events: readonly Pick<
    IncomeEventItem,
    "ticker" | "amount" | "pay_date" | "reimbursement" | "currency"
  >[],
  today: string,
): LendingWorth[] {
  const from = addDays(today, -365);
  const inside = (day: string) => day >= from && day <= today;
  return lendingByTicker(settlements, today).map((row) => {
    const rates = settlements
      .filter((s) => s.lender && s.ticker === row.ticker && inside(s.settled_on))
      .map((s) => s.rate)
      .sort((a, b) => Number(a) - Number(b));
    const held = positions.find((p) => p.ticker === row.ticker);
    const value = held?.market_value ?? held?.total_cost ?? "0.00";
    return {
      ticker: row.ticker,
      contracts: row.contracts,
      net: row.net,
      rates: { low: rates[0], high: rates[rates.length - 1] },
      yieldPct: toCents(value) > BigInt(0) ? percentOf(row.net, value, 2) : null,
      reimbursed: sumMoney(
        events
          .filter(
            (e) =>
              e.reimbursement &&
              e.ticker === row.ticker &&
              e.currency === "BRL" &&
              inside(e.pay_date),
          )
          .map((e) => e.amount),
      ),
    };
  });
}
