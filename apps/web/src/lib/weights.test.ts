import { describe, expect, it } from "vitest";

import { wholeWeight } from "./weights";

describe("wholeWeight", () => {
  it("divides the position value by the whole portfolio (stocks + fixed income)", () => {
    // R$ 2.000 a mercado numa carteira de R$ 10.000 (bolsa + renda fixa, sem a reserva).
    expect(wholeWeight({ market_value: "2000.00", total_cost: "1500.00" }, "10000.00")).toBe(
      "20.00",
    );
  });

  it("uses the cost when there is no quote, like the stock-market weight", () => {
    expect(wholeWeight({ market_value: null, total_cost: "1500.00" }, "10000.00")).toBe("15.00");
  });

  it("has no weight without a portfolio total", () => {
    expect(wholeWeight({ market_value: "1.00", total_cost: "1.00" }, "0.00")).toBeNull();
    expect(wholeWeight({ market_value: "1.00", total_cost: "1.00" }, null)).toBeNull();
  });
});
