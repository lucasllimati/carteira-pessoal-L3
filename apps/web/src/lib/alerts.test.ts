import { describe, expect, it } from "vitest";

import { portfolioAlerts } from "./alerts";
import type { ClassSlice, Position, WatchItem } from "./api";

const base: Omit<Position, "ticker"> = {
  quantity: "1",
  average_cost: "10",
  total_cost: "10.00",
  currency: "BRL",
  market_price: null,
  market_value: null,
  unrealized_profit: null,
  unrealized_pct: null,
  day_change_pct: null,
  price_vs_average_pct: null,
  quote_as_of: null,
  weight_pct: "10.00",
  asset_class: "acoes",
  cost_pending: false,
  income_received: "0.00",
  total_return: null,
  total_return_pct: null,
  day_change: null,
  ceiling_price: null,
  ceiling_gap_pct: null,
  bazin_ceiling: null,
  class_weight_pct: "50.00",
  target_pct: null,
  target_gap: null,
};
const position = (ticker: string, extra: Partial<Position> = {}): Position => ({
  ticker,
  ...base,
  ...extra,
});
const slice = (target: string | null): ClassSlice => ({
  currency: "BRL",
  asset_class: "acoes",
  current_value: "10.00",
  total_cost: "10.00",
  weight_pct: "100.00",
  target_pct: target,
  positions: 1,
  target_gap: null,
});
const watch = (ticker: string, gap: string | null): WatchItem => ({
  ticker,
  currency: "BRL",
  ceiling_price: "10",
  note: null,
  market_price: "9",
  day_change_pct: null,
  ceiling_gap_pct: gap,
});

describe("portfolioAlerts", () => {
  it("pede metas por classe quando não há nenhuma", () => {
    expect(portfolioAlerts([position("A")], [slice(null)], []).map((a) => a.kind)).toEqual([
      "class_targets",
    ]);
  });

  it("com metas por classe, pede as metas dos ativos", () => {
    expect(portfolioAlerts([position("A")], [slice("100.00")], []).map((a) => a.kind)).toEqual([
      "ticker_targets",
    ]);
  });

  it("conta custo a informar, acima do teto e lista abaixo do teto", () => {
    const alerts = portfolioAlerts(
      [
        position("A", { cost_pending: true, target_pct: "100.00" }),
        position("B", { ceiling_gap_pct: "-3.00" }),
      ],
      [slice("100.00")],
      [watch("W1", "5.00"), watch("W2", "-1.00"), watch("W3", null)],
    );

    expect(alerts.map((a) => [a.kind, a.count])).toEqual([
      ["cost_pending", 1],
      ["above_ceiling", 1],
      ["watch_below_ceiling", 1],
    ]);
  });
});
