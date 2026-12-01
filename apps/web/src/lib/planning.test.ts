import { describe, expect, it } from "vitest";

import { monthlyRate, simulate } from "./planning";

describe("monthlyRate", () => {
  it("turns a yearly rate into the equivalent monthly one", () => {
    expect(monthlyRate("12")).toBe("0.94887929");
    expect(monthlyRate("0")).toBe("0.00000000");
  });
});

describe("simulate", () => {
  it("adds the monthly contribution after each month's yield, in cents", () => {
    const result = simulate({
      start: "1000.00",
      monthly: "100.00",
      monthlyRatePct: "1.00000000",
      target: null,
      months: 2,
    });

    // 1000 → 1010 + 100 = 1110 → 1121,10 + 100 = 1221,10
    expect(result.points.map((p) => p.balance)).toEqual(["1000.00", "1110.00", "1221.10"]);
    expect(result.points.at(-1)?.contributed).toBe("1200.00");
  });

  it("says in which month the target is reached", () => {
    const result = simulate({
      start: "0.00",
      monthly: "500.00",
      monthlyRatePct: "0",
      target: "1600.00",
      months: 600,
    });

    expect(result.reachedAt).toBe(4);
    expect(result.points).toHaveLength(5);
  });

  it("is null when the target is not reached within the horizon", () => {
    const result = simulate({
      start: "0.00",
      monthly: "0.00",
      monthlyRatePct: "0",
      target: "10.00",
      months: 12,
    });

    expect(result.reachedAt).toBeNull();
    expect(result.points).toHaveLength(13);
  });

  it("is reached at month 0 when the start already covers the target", () => {
    expect(
      simulate({
        start: "50.00",
        monthly: "0.00",
        monthlyRatePct: "0",
        target: "10.00",
        months: 12,
      }).reachedAt,
    ).toBe(0);
  });
});
