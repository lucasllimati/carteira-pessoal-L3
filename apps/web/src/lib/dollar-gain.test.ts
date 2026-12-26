import { expect, it } from "vitest";

import type { DollarCost, Position } from "./api";
import { dollarGains, dollarGainTotal } from "./dollar-gain";

const position = (ticker: string, market_value: string | null, currency = "USD") =>
  ({ ticker, market_value, currency }) as Position;
const cost = (ticker: string, cost_usd: string, cost_brl: string): DollarCost => ({
  ticker,
  cost_usd,
  cost_brl,
  cost_pending: false,
});
const COSTS = [cost("VOO", "1000.00", "5000.00"), cost("AAPL", "500.00", "3000.00")];

it("separa o ganho do preço e o do dólar, e as partes somam o total", () => {
  const rows = dollarGains([position("AAPL", "400.00"), position("VOO", "1200.00")], COSTS, "5.50");
  // VOO: 1.200 × 5,50 − 5.000 = 1.600; preço 200 × 5,50 = 1.100; dólar 1.000 × 0,50 = 500.
  expect(rows[0]).toMatchObject({
    ticker: "VOO",
    total: "1600.00",
    fromPrice: "1100.00",
    fromDollar: "500.00",
    averageRate: "5.0000",
  });
  // AAPL caiu nos dois: −100 × 5,50 e 500 × (5,50 − 6,00).
  expect(rows[1]).toMatchObject({ total: "-800.00", fromPrice: "-550.00", fromDollar: "-250.00" });
  expect(dollarGainTotal(rows, COSTS)).toMatchObject({ total: "800.00", averageRate: "5.3333" });
});

it("sem cotação, sem custo ou em reais, o ativo fica de fora", () => {
  const list = [
    position("VOO", null),
    position("MSFT", "10.00"),
    position("ITSA4", "10.00", "BRL"),
  ];
  expect(dollarGains(list, COSTS, "5.50")).toEqual([]);
});
