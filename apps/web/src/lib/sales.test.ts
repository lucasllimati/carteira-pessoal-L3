import { describe, expect, it } from "vitest";

import type { Sale, YearCosts } from "@/lib/api";

import { salesByTicker, salesByYear, salesCurrencies, salesTotal } from "./sales";

const sale = (over: Partial<Sale>): Sale => ({
  trade_date: "2026-03-10",
  ticker: "ITSA4",
  quantity: "10",
  proceeds: "120.00",
  cost_basis: "100.00",
  profit: "20.00",
  currency: "BRL",
  cost_pending: false,
  ...over,
});
const costs: YearCosts[] = [
  { year: 2026, currency: "BRL", amount: "3.10" },
  { year: 2024, currency: "BRL", amount: "1.05" },
];

describe("salesTotal", () => {
  it("soma em centavos e calcula o resultado sobre o custo", () => {
    const total = salesTotal([
      sale({ proceeds: "0.10", cost_basis: "0.30", profit: "-0.20" }),
      sale({ proceeds: "0.20", cost_basis: "0.10", profit: "0.10" }),
    ]);
    expect(total).toMatchObject({ count: 2, proceeds: "0.30", cost: "0.40", profit: "-0.10" });
    expect(total.pct).toBe("-25.00");
  });

  it("não dá percentual com custo a informar nem com custo zero", () => {
    expect(salesTotal([sale({}), sale({ cost_pending: true })])).toMatchObject({
      pct: null,
      pending: true,
    });
    expect(salesTotal([sale({ cost_basis: "0.00", profit: "120.00" })]).pct).toBeNull();
    expect(salesTotal([])).toMatchObject({ count: 0, proceeds: "0.00", pct: null });
  });
});

describe("salesByYear", () => {
  it("mostra o ano mais recente primeiro e o ano que só teve custos", () => {
    const rows = salesByYear([sale({ trade_date: "2025-12-30" }), sale({}), sale({})], costs);
    expect(rows.map((r) => [r.label, r.count, r.profit, r.fees])).toEqual([
      ["2026", 2, "40.00", "3.10"],
      ["2025", 1, "20.00", "0.00"],
      ["2024", 0, "0.00", "1.05"],
    ]);
  });
});

describe("salesByTicker", () => {
  it("junta as vendas do mesmo código, em ordem alfabética e sem custos do ano", () => {
    const rows = salesByTicker([sale({ ticker: "VALE3" }), sale({}), sale({ ticker: "VALE3" })]);
    expect(rows.map((r) => [r.label, r.count, r.fees])).toEqual([
      ["ITSA4", 1, null],
      ["VALE3", 2, null],
    ]);
  });
});

it("salesCurrencies junta vendas e custos, reais primeiro", () => {
  expect(salesCurrencies([sale({ currency: "USD" })], costs)).toEqual(["BRL", "USD"]);
  expect(salesCurrencies([], [])).toEqual([]);
});
