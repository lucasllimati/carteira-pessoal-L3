import { describe, expect, it } from "vitest";

import { analysisScope } from "./analysis-scope";
import type { Position, WatchItem } from "./api";

function position(ticker: string, extra: Partial<Position> = {}): Position {
  return {
    ticker,
    name: null,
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

function watchItem(ticker: string, currency: "BRL" | "USD" = "BRL"): WatchItem {
  return {
    ticker,
    currency,
    asset_class: "acoes",
    ceiling_price: null,
    max_price_to_book: null,
    priority: null,
    note: null,
    market_price: null,
    quote_as_of: null,
    day_change_pct: null,
    ceiling_gap_pct: null,
  };
}

const HELD = [
  position("EGIE3", { name: "Engie Brasil" }),
  position("KLBN4", { name: "Klabin" }),
  position("MXRF11", { asset_class: "fiis", name: "Maxi Renda" }),
  position("AAPL", { currency: "USD", asset_class: "stocks", name: "Apple" }),
];
const WATCH = [watchItem("SANB4"), watchItem("MSFT", "USD")];

describe("analysisScope", () => {
  it("sem filtro mostra a moeda toda, carteira e acompanhamento", () => {
    const scope = analysisScope(HELD, WATCH, { currency: "BRL", assetClass: null, search: "" });
    expect(scope.positions.map((p) => p.ticker)).toEqual(["EGIE3", "KLBN4", "MXRF11"]);
    expect(scope.watch.map((w) => w.ticker)).toEqual(["SANB4"]);
    expect(scope.searching).toBe(false);
    expect(scope.nothingFound).toBe(false);
  });

  it("a classe recorta a carteira e não o acompanhamento", () => {
    const scope = analysisScope(HELD, WATCH, { currency: "BRL", assetClass: "fiis", search: "" });
    expect(scope.positions.map((p) => p.ticker)).toEqual(["MXRF11"]);
    expect(scope.watch.map((w) => w.ticker)).toEqual(["SANB4"]);
  });

  it("a busca acha pelo código, sem maiúscula, e pelo nome, sem acento", () => {
    const byCode = analysisScope(HELD, WATCH, {
      currency: "BRL",
      assetClass: null,
      search: " egie",
    });
    expect(byCode.positions.map((p) => p.ticker)).toEqual(["EGIE3"]);
    // A recomendação de compra segue vendo a classe inteira.
    expect(byCode.inClass.map((p) => p.ticker)).toEqual(["EGIE3", "KLBN4", "MXRF11"]);
    expect(byCode.watch).toEqual([]);
    expect(byCode.searching).toBe(true);
    const byName = analysisScope(HELD, WATCH, {
      currency: "BRL",
      assetClass: null,
      search: "MÁXI",
    });
    expect(byName.positions.map((p) => p.ticker)).toEqual(["MXRF11"]);
  });

  it("a busca vale também para o acompanhamento", () => {
    const scope = analysisScope(HELD, WATCH, { currency: "BRL", assetClass: null, search: "sanb" });
    expect(scope.positions).toEqual([]);
    expect(scope.watch.map((w) => w.ticker)).toEqual(["SANB4"]);
    expect(scope.nothingFound).toBe(false);
  });

  it("classe e busca juntas se somam", () => {
    const hit = analysisScope(HELD, WATCH, { currency: "BRL", assetClass: "acoes", search: "k" });
    expect(hit.positions.map((p) => p.ticker)).toEqual(["KLBN4"]);
    const miss = analysisScope(HELD, [], { currency: "BRL", assetClass: "fiis", search: "klbn" });
    expect(miss.positions).toEqual([]);
    expect(miss.nothingFound).toBe(true);
  });

  it("não mistura moedas: busca em reais não acha o que está em dólar", () => {
    const brl = analysisScope(HELD, WATCH, { currency: "BRL", assetClass: null, search: "aapl" });
    expect(brl.nothingFound).toBe(true);
    const usd = analysisScope(HELD, WATCH, { currency: "USD", assetClass: null, search: "aapl" });
    expect(usd.positions.map((p) => p.ticker)).toEqual(["AAPL"]);
    expect(usd.nothingFound).toBe(false);
  });

  it("espaços sozinhos não contam como busca", () => {
    const scope = analysisScope(HELD, WATCH, { currency: "BRL", assetClass: null, search: "   " });
    expect(scope.searching).toBe(false);
    expect(scope.positions).toHaveLength(3);
  });
});
