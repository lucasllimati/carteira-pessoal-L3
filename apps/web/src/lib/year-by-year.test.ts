import { describe, expect, it } from "vitest";

import { yearByYear } from "./year-by-year";

const point = (date: string, market: string, contributed: string, income: string) => ({
  date,
  market_value: market,
  contributed,
  income,
});

const points = [
  point("2024-03-01", "1000.00", "1000.00", "0.00"),
  point("2024-12-30", "1200.00", "1100.00", "20.00"),
  point("2025-06-02", "1500.00", "1400.00", "35.00"),
  point("2025-12-30", "1300.00", "1400.00", "60.00"),
  point("2026-03-10", "1450.00", "1450.00", "70.00"),
];

describe("yearByYear", () => {
  it("cada ano liga início + dinheiro novo + valorização ao fim, do mais recente", () => {
    const rows = yearByYear(points, "2026-03-10");

    expect(rows.map((r) => r.year)).toEqual([2026, 2025, 2024]);
    expect(rows[1]).toEqual({
      year: 2025,
      partial: false,
      start: "1200.00",
      newMoney: "300.00",
      result: "-200.00",
      income: "40.00",
      gain: "-160.00",
      end: "1300.00",
      endDate: "2025-12-30",
    });
  });

  it("o primeiro ano começa do zero", () => {
    const first = yearByYear(points, "2026-03-10").at(-1);

    expect(first).toMatchObject({
      start: "0.00",
      newMoney: "1100.00",
      result: "100.00",
      income: "20.00",
      gain: "120.00",
    });
  });

  it("o ano de hoje vai até hoje", () => {
    expect(yearByYear(points, "2026-03-10")[0]).toMatchObject({
      year: 2026,
      partial: true,
      start: "1300.00",
      newMoney: "50.00",
      result: "100.00",
      income: "10.00",
      endDate: "2026-03-10",
    });
  });

  it("sem série, sem linhas", () => {
    expect(yearByYear([], "2026-03-10")).toEqual([]);
  });
});
