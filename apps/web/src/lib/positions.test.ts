import { describe, expect, it } from "vitest";

import type { Position } from "./api";
import { classCounts, filterPositions, positionTotals, sortPositions } from "./positions";

function position(ticker: string, extra: Partial<Position> = {}): Position {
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
    recurring_per_share: null,
    months_held: null,
    class_weight_pct: "50.00",
    target_pct: null,
    target_gap: null,
    ...extra,
  };
}

const ALL = [
  position("ITSA4", { total_cost: "100.00", market_value: "150.00", unrealized_pct: "50.00" }),
  position("MXRF11", { asset_class: "fiis", total_cost: "300.00", unrealized_pct: "-5.00" }),
  position("BBAS3", { total_cost: "200.00", market_value: "90.00", unrealized_pct: "-55.00" }),
  position("VOO", { currency: "USD", asset_class: "etfs_exterior", total_cost: "500.00" }),
];

describe("filterPositions", () => {
  it("filtra por moeda, classe e código (sem diferenciar maiúsculas)", () => {
    expect(
      filterPositions(ALL, { currency: "BRL", assetClass: null, search: "" }).map((p) => p.ticker),
    ).toEqual(["ITSA4", "MXRF11", "BBAS3"]);
    expect(
      filterPositions(ALL, { currency: "BRL", assetClass: "fiis", search: "" }).map(
        (p) => p.ticker,
      ),
    ).toEqual(["MXRF11"]);
    expect(
      filterPositions(ALL, { currency: "BRL", assetClass: null, search: "bb" }).map(
        (p) => p.ticker,
      ),
    ).toEqual(["BBAS3"]);
  });
});

describe("classCounts", () => {
  it("busca também pelo nome, sem acento", () => {
    const list = [position("ITSA4", { name: "Itaúsa" }), position("VALE3")];
    const found = (search: string) =>
      filterPositions(list, { currency: "BRL", assetClass: null, search }).map((p) => p.ticker);
    expect(found("itausa")).toEqual(["ITSA4"]);
    expect(found("vale")).toEqual(["VALE3"]);
  });

  it("conta os ativos de cada classe da moeda, na ordem das classes", () => {
    expect(classCounts(ALL, "BRL")).toEqual([
      { of: { asset_class: "acoes", custom_class: null }, count: 2 },
      { of: { asset_class: "fiis", custom_class: null }, count: 1 },
    ]);
  });

  it("a classe criada conta separada da base e vem depois dela", () => {
    const gold = { id: "c1", name: "Ouro" };
    const list = [position("GOLD11", { custom_class: gold }), position("ITSA4")];
    const custom = [{ ...gold, currency: "BRL" as const, base_class: "acoes" as const }];
    expect(classCounts(list, "BRL", custom)).toEqual([
      { of: { asset_class: "acoes", custom_class: null }, count: 1 },
      { of: { asset_class: "acoes", custom_class: gold }, count: 1 },
    ]);
  });
});

describe("sortPositions", () => {
  const brl = ALL.slice(0, 3);

  it("por valor atual usa o mercado ou, sem cotação, o custo", () => {
    expect(sortPositions(brl, "value").map((p) => p.ticker)).toEqual(["MXRF11", "ITSA4", "BBAS3"]);
  });

  it("por resultado deixa quem não tem número por último", () => {
    const rows = [...brl, position("NONE")];
    expect(sortPositions(rows, "result").map((p) => p.ticker)).toEqual([
      "ITSA4",
      "MXRF11",
      "BBAS3",
      "NONE",
    ]);
  });

  it("por código em ordem alfabética", () => {
    expect(sortPositions(brl, "ticker").map((p) => p.ticker)).toEqual(["BBAS3", "ITSA4", "MXRF11"]);
  });
});

describe("positionTotals", () => {
  it("with the whole list, follows the portfolio summary so the screens agree to the cent", () => {
    const rows = [position("VOO", { total_cost: "100.01", market_value: "130.01" })];
    const whole = { total_cost: "100.00", current_value: "130.00", unrealized_profit: "30.00" };
    expect(positionTotals(rows, whole)).toMatchObject({
      cost: "100.00",
      value: "130.00",
      result: "30.00",
    });
    expect(positionTotals(rows).cost).toBe("100.01");
  });

  it("sums what was invested, the current value and the result of the quoted ones", () => {
    const totals = positionTotals([
      position("ITSA4", {
        total_cost: "100.00",
        market_value: "130.00",
        unrealized_profit: "30.00",
        income_received: "5.00",
      }),
      position("XPLG11", { total_cost: "50.00", income_received: "2.50" }),
    ]);

    expect(totals).toEqual({
      cost: "150.00",
      value: "180.00",
      result: "30.00",
      income: "7.50",
      withoutQuote: 1,
    });
  });

  it("has no result when nothing has a quote", () => {
    expect(positionTotals([position("A")]).result).toBeNull();
    expect(positionTotals([])).toEqual({
      cost: "0.00",
      value: "0.00",
      result: null,
      income: "0.00",
      withoutQuote: 0,
    });
  });
});
