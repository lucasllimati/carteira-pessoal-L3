import { describe, expect, it } from "vitest";

import { ceilingFor, DEFAULT_YIELD, shortBasis } from "./ceiling";

describe("ceilingFor", () => {
  it("divides the yearly income per share by the wanted yield", () => {
    expect(ceilingFor("0.5", DEFAULT_YIELD)).toBe("8.33");
    expect(ceilingFor("0.6", "6")).toBe("10.00");
    expect(ceilingFor("0.6", "7,5")).toBe("8.00");
    expect(ceilingFor("1.23456789", "10")).toBe("12.35");
  });

  it("rounds half to even, like the API", () => {
    expect(ceilingFor("0.00125", "10")).toBe("0.01");
    expect(ceilingFor("0.0015", "10")).toBe("0.02");
    expect(ceilingFor("0.0025", "10")).toBe("0.02");
  });

  it("gives nothing for an empty, zero or absurd yield", () => {
    for (const typed of ["", "0", "abc", "101"]) expect(ceilingFor("0.5", typed)).toBeNull();
  });
});

describe("shortBasis", () => {
  it("warns only when the asset was held for less than a year", () => {
    expect(shortBasis(12)).toBeNull();
    expect(shortBasis(null)).toBeNull();
    expect(shortBasis(5)).toContain("Baseado em 5 meses");
    expect(shortBasis(1)).toContain("Baseado em 1 mês:");
    expect(shortBasis(0)).toContain("menos de 1 mês");
  });
});
