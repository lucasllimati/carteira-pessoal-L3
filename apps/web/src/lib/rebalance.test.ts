import { describe, expect, it } from "vitest";

import type { Position, TickerTarget } from "./api";
import { ceilingStatus, targetGap, tickerTargetRows, tickerTargetsSum } from "./rebalance";

function position(ticker: string, overrides: Partial<Position> = {}): Position {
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
    ...overrides,
  };
}

describe("ceilingStatus", () => {
  it("diz quanto o preço está abaixo do teto", () => {
    expect(ceilingStatus("20.00")).toEqual({ kind: "below", pct: "20.00" });
  });

  it("diz quanto passou do teto, sem o sinal", () => {
    expect(ceilingStatus("-7.14")).toEqual({ kind: "above", pct: "7.14" });
  });

  it("no teto (ou sem cotação) não tem distância", () => {
    expect(ceilingStatus("0.00")).toEqual({ kind: "at", pct: "0.00" });
    expect(ceilingStatus(null)).toBeNull();
  });
});

describe("targetGap", () => {
  it("separa o que falta do que passou da meta", () => {
    expect(targetGap("120.00")).toEqual({ kind: "missing", amount: "120.00" });
    expect(targetGap("-120.00")).toEqual({ kind: "above", amount: "120.00" });
  });

  it("diferença de centavos conta como na meta", () => {
    expect(targetGap("0.00")).toEqual({ kind: "on_target", amount: "0.00" });
    expect(targetGap("-0.00")).toEqual({ kind: "on_target", amount: "0.00" });
    expect(targetGap(null)).toBeNull();
  });
});

describe("tickerTargetsSum", () => {
  const targets: TickerTarget[] = [
    { currency: "BRL", asset_class: "acoes", ticker: "ITSA4", target_pct: "60.00" },
    { currency: "BRL", asset_class: "acoes", ticker: "VALE3", target_pct: "12.50" },
    { currency: "USD", asset_class: "acoes", ticker: "X", target_pct: "100.00" },
  ];

  it("soma em centésimos só as metas da classe e da moeda", () => {
    expect(tickerTargetsSum(targets, "BRL", "acoes")).toBe(7250);
  });

  it("sem metas na classe não há soma", () => {
    expect(tickerTargetsSum(targets, "BRL", "fiis")).toBeNull();
  });
});

describe("tickerTargetRows", () => {
  const targets: TickerTarget[] = [
    { currency: "BRL", asset_class: "acoes", ticker: "ITSA4", target_pct: "60.00" },
    { currency: "BRL", asset_class: "acoes", ticker: "VALE3", target_pct: "40.00" },
    { currency: "BRL", asset_class: "fiis", ticker: "MXRF11", target_pct: "100.00" },
  ];

  it("junta os ativos da classe com os que só têm meta, com o valor no formato do campo", () => {
    const positions = [
      position("ITSA4"),
      position("BBAS3"),
      position("MXRF11", { asset_class: "fiis" }),
      position("VOO", { currency: "USD", asset_class: "etfs_exterior" }),
    ];

    const rows = tickerTargetRows(positions, targets, "BRL", "acoes");

    expect(rows).toEqual([
      { ticker: "BBAS3", value: "", held: true },
      { ticker: "ITSA4", value: "60", held: true },
      { ticker: "VALE3", value: "40", held: false },
    ]);
  });

  it("mantém as casas decimais da meta", () => {
    const rows = tickerTargetRows(
      [position("ITSA4")],
      [{ currency: "BRL", asset_class: "acoes", ticker: "ITSA4", target_pct: "33.50" }],
      "BRL",
      "acoes",
    );

    expect(rows[0]?.value).toBe("33,5");
  });
});
