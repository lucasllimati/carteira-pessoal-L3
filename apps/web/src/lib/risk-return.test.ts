import { expect, it } from "vitest";

import type { AssetPriceTrend, Position } from "./api";
import { riskReturn, yearlySpread } from "./risk-return";

const trend = (ticker: string, volatility_pct: string | null, change: string | null) =>
  ({
    ticker,
    volatility_pct,
    changes: [{ days: 365, change_pct: change, since: null, unavailable: null }],
  }) as unknown as AssetPriceTrend;
const position = (ticker: string) =>
  ({ ticker, market_value: "100.00", total_cost: "90.00" }) as unknown as Position;

it("só entra quem tem a oscilação e a variação", () => {
  const rows = riskReturn(
    [position("ITSA4"), position("NOVO3"), position("SPLT3"), position("SUMIU3")],
    [trend("ITSA4", "20.50", "-3.10"), trend("NOVO3", null, "2.00"), trend("SPLT3", "30.00", null)],
  );
  expect(rows.map((r) => [r.position.ticker, r.volatility, r.change, r.value])).toEqual([
    ["ITSA4", 20.5, -3.1, "100.00"],
  ]);
});

it("a oscilação da série é a mesma conta da API: 1% por dia dá perto de 16% ao ano", () => {
  let price = 100;
  const values = Array.from({ length: 101 }, (_, n) => {
    const now = price;
    price *= n % 2 === 0 ? 1.01 : 0.99;
    return String(now);
  });
  expect(yearlySpread(values)?.toFixed(2)).toBe("15.95");
  expect(yearlySpread(values.slice(0, 60))).toBeNull();
  expect(yearlySpread(values.map(() => null))).toBeNull();
});
