import { describe, expect, it } from "vitest";

import { goalPace, goalProgress } from "./goals";

describe("goalProgress", () => {
  it("says how far it is and how much per month until the target month", () => {
    expect(goalProgress("25000.00", "100000.00", "2027-12", "2026-12")).toEqual({
      pct: "25.0",
      missing: "75000.00",
      months: 12,
      perMonth: "6250.00",
      reached: false,
      dueNow: false,
      late: false,
    });
  });

  it("is reached at or above the target, with nothing missing", () => {
    expect(goalProgress("120.00", "100.00", null, "2026-12")).toMatchObject({
      reached: true,
      missing: "0.00",
      perMonth: null,
    });
  });

  it("is late when the target month passed", () => {
    expect(goalProgress("10.00", "100.00", "2026-11", "2026-12")).toMatchObject({
      late: true,
      months: null,
      perMonth: null,
    });
  });

  it("is not late during the target month itself", () => {
    expect(goalProgress("10.00", "100.00", "2026-12", "2026-12")).toMatchObject({
      late: false,
      dueNow: true,
      months: null,
    });
  });

  it("turns the year without counting January as past", () => {
    expect(goalProgress("10.00", "100.00", "2027-01", "2026-12")).toMatchObject({
      late: false,
      dueNow: false,
      months: 1,
    });
  });

  it("counts a negative net worth as zero progress", () => {
    expect(goalProgress("-50.00", "100.00", null, "2026-12").pct).toBe("0.0");
  });
});

describe("goalPace", () => {
  const progress = goalProgress("25000.00", "100000.00", "2027-12", "2026-12");

  it("gives the net worth pace as money to put in each month", () => {
    expect(goalPace("net_worth", progress)?.replace(/\s/g, " ")).toBe(
      "R$ 6.250,00 por mês nos próximos 12 meses",
    );
  });

  it("one month left is singular", () => {
    const close = goalProgress("90000.00", "100000.00", "2027-01", "2026-12");
    expect(goalPace("net_worth", close)?.replace(/\s/g, " ")).toMatch(/por mês no próximo mês$/);
  });

  it("never shows the income gap as a monthly contribution", () => {
    const income = goalProgress("300.00", "1000.00", "2027-12", "2026-12");
    expect(goalPace("passive_income", income)).toBe(
      "para saber quanto aportar, use o simulador da Análise",
    );
  });

  it("says nothing without a target month or once reached", () => {
    expect(goalPace("net_worth", goalProgress("1.00", "2.00", null, "2026-12"))).toBeNull();
    expect(
      goalPace("passive_income", goalProgress("3.00", "2.00", "2027-01", "2026-12")),
    ).toBeNull();
  });
});
