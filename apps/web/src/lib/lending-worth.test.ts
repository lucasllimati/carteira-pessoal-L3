import { expect, it } from "vitest";

import type { LendingSettlement, Position } from "./api";
import { lendingWorth } from "./lending-worth";

const TODAY = "2026-12-26";
const settled = (
  ticker: string,
  net: string,
  rate: string,
  settled_on = "2026-06-10",
  lender = true,
) => ({ ticker, net, gross: net, rate, settled_on, lender }) as LendingSettlement;
const event = (
  ticker: string,
  amount: string,
  reimbursement: boolean,
  pay_date = "2026-05-02",
) => ({
  ticker,
  amount,
  reimbursement,
  pay_date,
  currency: "BRL" as const,
});
const position = (ticker: string, market_value: string | null) =>
  ({ ticker, market_value, total_cost: "500.00" }) as Position;

it("mostra o rendimento sobre a posição, as taxas e os reembolsos de 12 meses", () => {
  const rows = lendingWorth(
    [
      settled("BBAS3", "10.00", "10.5"),
      settled("BBAS3", "5.00", "2.25"),
      settled("BBAS3", "99.00", "50", "2025-01-01"), // fora dos 12 meses
      settled("BBAS3", "99.00", "50", "2026-06-10", false), // pegou emprestado
      settled("VALE3", "1.00", "0.5"),
    ],
    [position("BBAS3", "1000.00")],
    [event("BBAS3", "30.00", true), event("BBAS3", "40.00", false), event("VALE3", "7.00", true)],
    TODAY,
  );
  expect(rows).toEqual([
    {
      ticker: "BBAS3",
      contracts: 2,
      net: "15.00",
      rates: { low: "2.25", high: "10.5" },
      yieldPct: "1.50",
      reimbursed: "30.00",
    },
    expect.objectContaining({ ticker: "VALE3", yieldPct: null, reimbursed: "7.00" }),
  ]);
});

it("sem cotação, usa o custo", () => {
  const rows = lendingWorth([settled("BBAS3", "5.00", "1")], [position("BBAS3", null)], [], TODAY);
  expect(rows[0].yieldPct).toBe("1.00");
});
