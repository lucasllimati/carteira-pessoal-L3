import { describe, expect, it } from "vitest";

import { annualized, indexPct, monthGrid, periodStart, shareOfCdi } from "./returns";

describe("periodStart", () => {
  it("goes back one or five years, or keeps everything", () => {
    expect(periodStart("12m", "2026-12-01")).toBe("2025-12-01");
    expect(periodStart("5y", "2026-12-01")).toBe("2021-12-01");
    expect(periodStart("all", "2026-12-01")).toBeNull();
  });
  it("lands on the last day when the month is shorter", () => {
    expect(periodStart("12m", "2028-02-29")).toBe("2027-02-28");
  });
});

describe("indexPct", () => {
  it("turns a base-100 index into the signed change", () => {
    expect(indexPct("110.0000")).toBe("10.00");
    expect(indexPct("98.7650")).toBe("-1.24");
    expect(indexPct("100.0000")).toBe("0.00");
  });
});

describe("monthGrid", () => {
  it("puts each month in its year row, newest year first, with the year total", () => {
    const grid = monthGrid(
      [
        { month: "2025-11", portfolio: "1.50", cdi: "0.90", gain: "15.00", income: "0.00" },
        { month: "2026-01", portfolio: "-2.00", cdi: "1.00", gain: "-20.00", income: "0.00" },
      ],
      [
        { year: 2025, portfolio: "1.50", cdi: "0.90", gain: "15.00", income: "0.00" },
        { year: 2026, portfolio: "-2.00", cdi: "1.00", gain: "-20.00", income: "0.00" },
      ],
    );

    expect(grid.map((row) => row.year)).toEqual([2026, 2025]);
    expect(grid[0].months[0]).toEqual({ portfolio: "-2.00", cdi: "1.00" });
    expect(grid[0].months[1]).toBeNull();
    expect(grid[1].months[10]).toEqual({ portfolio: "1.50", cdi: "0.90" });
    expect(grid[1].total).toEqual({ portfolio: "1.50", cdi: "0.90" });
  });
});

describe("annualized", () => {
  it("turns the period return into a yearly rate (CAGR)", () => {
    // 21% in two years = 10% a year.
    expect(annualized("21.00", "2025-01-01", "2027-01-01")).toBe("10.00");
  });

  it("is null under a year, where annualizing would only exaggerate", () => {
    expect(annualized("5.00", "2026-01-01", "2026-12-30")).toBeNull();
  });

  it("is null without a number or after losing everything", () => {
    expect(annualized(null, "2020-01-01", "2026-01-01")).toBeNull();
    expect(annualized("-100.00", "2020-01-01", "2026-01-01")).toBeNull();
  });
});

describe("shareOfCdi", () => {
  it("says how much of the CDI the portfolio made", () => {
    expect(shareOfCdi("12.00", "10.00")).toBe("120");
    expect(shareOfCdi("-2.00", "10.00")).toBe("-20");
  });

  it("is null when the CDI is missing or not positive", () => {
    expect(shareOfCdi("12.00", null)).toBeNull();
    expect(shareOfCdi("12.00", "0.00")).toBeNull();
    expect(shareOfCdi(null, "10.00")).toBeNull();
  });
});
