import { describe, expect, it } from "vitest";

import type { AssetProfile, Position, YearCosts } from "./api";
import { portfolioCost } from "./portfolio-cost";

const position = (ticker: string, asset_class: string, value: string, currency = "BRL") =>
  ({ ticker, asset_class, currency, market_value: value, total_cost: "1.00" }) as Position;
const profile = (ticker: string, annual_fee_pct: string | null) =>
  ({ ticker, annual_fee_pct }) as AssetProfile;
const DATA = {
  positions: [
    position("BOVA11", "etfs", "10000.00"),
    position("HGLG11", "fiis", "20000.00"),
    position("ITSA4", "acoes", "10000.00"),
    position("VOO", "etfs", "5000.00", "USD"),
  ],
  trading_costs: [
    { year: 2026, currency: "BRL", amount: "25.00" },
    { year: 2025, currency: "BRL", amount: "900.00" },
    { year: 2026, currency: "USD", amount: "3.00" },
  ] as YearCosts[],
};

describe("quanto custa a carteira", () => {
  it("soma as negociações do ano e a taxa informada, na moeda escolhida", () => {
    const cost = portfolioCost(
      DATA,
      [profile("BOVA11", "0.1"), profile("HGLG11", null)],
      "BRL",
      2026,
    );

    expect(cost.trading).toBe("25.00");
    expect(cost.fees).toBe("10.00"); // 0,1% de 10 mil
    expect(cost.total).toBe("35.00");
    expect(cost.pct).toBe("0.09"); // de 40 mil
    expect(cost.funds.map((item) => [item.ticker, item.yearly])).toEqual([
      ["HGLG11", null],
      ["BOVA11", "10.00"],
    ]);
  });

  it("ação só entra na lista quando tem taxa informada", () => {
    const tickers = (fee: string | null) =>
      portfolioCost(DATA, [profile("ITSA4", fee)], "BRL", 2026).funds.map((item) => item.ticker);

    expect(tickers(null)).not.toContain("ITSA4");
    expect(tickers("0.5")).toContain("ITSA4");
  });

  it("não mistura moedas e usa o valor aplicado sem cotação", () => {
    const usd = portfolioCost(DATA, [profile("VOO", "0.03")], "USD", 2026);
    const noQuote = { ...position("VOO", "etfs", "0", "USD"), market_value: null };
    const cost = portfolioCost({ ...DATA, positions: [noQuote] }, [], "USD", 2026);

    expect([usd.trading, usd.fees]).toEqual(["3.00", "1.50"]);
    expect(cost.funds[0].value).toBe("1.00");
  });
});
