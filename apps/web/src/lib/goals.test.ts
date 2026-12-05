import { describe, expect, it } from "vitest";

import { goalProgress } from "./goals";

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
