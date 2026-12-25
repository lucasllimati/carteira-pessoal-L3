import { describe, expect, it } from "vitest";

import type { Position } from "@/lib/api";

import { buildRows } from "./allocation-list";

function position(ticker: string, weight: string): Position {
  return {
    ticker,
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
    weight_pct: weight,
    asset_class: "acoes",
    cost_pending: false,
    income_received: "0.00",
    total_return: null,
    total_return_pct: null,
    day_change: null,
    ceiling_price: null,
    ceiling_gap_pct: null,
    bazin_ceiling: null,
    recurring_per_share: null,
    months_held: null,
    class_weight_pct: "100.00",
    target_pct: null,
    target_gap: null,
  };
}

describe("buildRows", () => {
  it("ordena do maior para o menor peso", () => {
    const rows = buildRows([position("A", "10"), position("B", "60"), position("C", "30")]);

    expect(rows.map((row) => row.label)).toEqual(["B", "C", "A"]);
  });

  it("junta do 8º ativo em diante numa linha sem valor", () => {
    const positions = Array.from({ length: 10 }, (_, i) => position(`T${i}`, String(10 - i)));

    const rows = buildRows(positions);

    expect(rows).toHaveLength(8);
    expect(rows[7]).toMatchObject({ label: "3 outros", value: null, weightText: "6.00" });
  });

  it("usa o valor de mercado quando há cotação, senão o custo", () => {
    const quoted = { ...position("A", "50"), market_value: "12.00" };

    const rows = buildRows([quoted, position("B", "50")]);

    expect(rows.map((row) => row.value)).toEqual(["12.00", "10.00"]);
  });
});
