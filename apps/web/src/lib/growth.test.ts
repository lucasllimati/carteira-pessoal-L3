import { describe, expect, it } from "vitest";

import type { PortfolioReturns, ValuePoint } from "./api";
import { growthRows, monthsBefore, returnOver } from "./growth";

const point = (date: string, market_value: string, contributed: string, income = "0.00") =>
  ({ date, market_value, contributed, income }) as ValuePoint;

describe("monthsBefore", () => {
  it("volta meses e cabe no mês mais curto", () => {
    expect(monthsBefore("2026-03-31", 1)).toBe("2026-02-28");
    expect(monthsBefore("2026-12-30", 24)).toBe("2024-12-30");
    expect(monthsBefore("2026-01-15", 1)).toBe("2025-12-15");
  });
});

describe("growthRows", () => {
  const points = [
    point("2026-06-01", "1000.00", "1000.00"),
    point("2026-09-30", "1200.00", "1100.00", "10.00"),
    point("2026-11-30", "1300.00", "1100.00", "30.00"),
    point("2026-12-30", "1950.00", "1600.00", "45.00"),
  ];

  it("separa o dinheiro novo da valorização, e as duas somam a mudança", () => {
    const month = growthRows(points).find((row) => row.label === "1 mês");
    expect(month).toEqual({
      label: "1 mês",
      since: "2026-11-30",
      change: "650.00",
      pct: "50.00",
      contributed: "500.00",
      appreciation: "150.00",
      income: "15.00",
    });
  });

  it("período maior que o histórico não aparece; Tudo parte do zero", () => {
    const rows = growthRows(points);
    expect(rows.map((row) => row.label)).toEqual(["1 mês", "3 meses", "6 meses", "Tudo"]);
    expect(rows.at(-1)).toMatchObject({
      change: "1950.00",
      pct: null,
      contributed: "1600.00",
      appreciation: "350.00",
    });
  });

  it("sem série, sem linhas", () => {
    expect(growthRows([])).toEqual([]);
  });
});

describe("returnOver", () => {
  const data = (points: object[]) => ({ points }) as unknown as PortfolioReturns;

  it("compõe a variação do período, com o CDI ao lado", () => {
    expect(
      returnOver(
        data([
          { date: "2025-12-30", portfolio: "110.0000", cdi: "105.0000" },
          { date: "2026-12-30", portfolio: "121.0000", cdi: null },
        ]),
        12,
      ),
    ).toEqual({ pct: "10.00", cdi: null });
  });

  it("histórico mais curto que o período não tem número", () => {
    expect(returnOver(data([{ date: "2026-10-01", portfolio: "100", cdi: null }]), 12)).toBeNull();
  });
});
