import { describe, expect, it } from "vitest";

import type { MonthFlow } from "./api";
import { shiftMonth } from "./finance";
import { flowColumns, flowsIn, inTradePeriod, tradeYears } from "./trade-periods";

const flows = (count: number, last = "2026-12"): MonthFlow[] =>
  Array.from({ length: count }, (_, i) => ({
    month: shiftMonth(last, i - count + 1),
    currency: "BRL",
    bought: "100.10",
    sold: "10.00",
    invested: "0.00",
  }));

describe("flowsIn", () => {
  it("corta os últimos meses do período, e Tudo traz o histórico inteiro", () => {
    expect(flowsIn(flows(80), "6m")).toHaveLength(6);
    expect(flowsIn(flows(80), "5y")).toHaveLength(60);
    expect(flowsIn(flows(80), "all")).toHaveLength(80);
    expect(flowsIn(flows(3), "12m")).toHaveLength(3);
  });
});

describe("flowColumns", () => {
  it("até dois anos, uma coluna por mês", () => {
    expect(flowColumns(flows(24))).toHaveLength(24);
  });

  it("mais de dois anos, uma por ano com a soma exata e o começo parcial dito", () => {
    const columns = flowColumns(flows(26));
    expect(columns.map((c) => [c.key, c.bought, c.sold])).toEqual([
      ["2024", "200.20", "20.00"],
      ["2025", "1201.20", "120.00"],
      ["2026", "1201.20", "120.00"],
    ]);
    expect(columns[0].title).toMatch(/^2024, desde novembro/i);
    expect(columns[1].title).toBe("2025");
  });
});

describe("inTradePeriod", () => {
  it("6 meses conta o mês em curso e os 5 anteriores", () => {
    expect(inTradePeriod("2026-07-01", "6m", "2026-12")).toBe(true);
    expect(inTradePeriod("2026-06-30", "6m", "2026-12")).toBe(false);
    expect(inTradePeriod("2026-01-01", "12m", "2026-12")).toBe(true);
    expect(inTradePeriod("2025-12-31", "12m", "2026-12")).toBe(false);
  });

  it("por ano e tudo", () => {
    expect(inTradePeriod("2020-03-18", "2020", "2026-12")).toBe(true);
    expect(inTradePeriod("2021-03-18", "2020", "2026-12")).toBe(false);
    expect(inTradePeriod("2001-03-18", "all", "2026-12")).toBe(true);
  });
});

it("tradeYears: sem repetir, o mais novo primeiro", () => {
  const trades = ["2020-01-01", "2026-01-01", "2020-05-01"].map((d) => ({ trade_date: d }));
  expect(tradeYears(trades)).toEqual(["2026", "2020"]);
});
