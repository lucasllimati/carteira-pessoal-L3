import { describe, expect, it } from "vitest";

import { dayMovers } from "./movers";

const row = (ticker: string, day_change: string | null, day_change_pct: string | null) => ({
  ticker,
  currency: "BRL" as const,
  day_change,
  day_change_pct,
});

describe("dayMovers", () => {
  it("orders by the money that moved, not by the percentage", () => {
    const rows = [row("PEQ", "2.00", "9.00"), row("GRANDE", "-150.00", "-0.50")];

    expect(dayMovers(rows).map((r) => r.ticker)).toEqual(["GRANDE", "PEQ"]);
  });

  it("leaves out who has no change and puts last who has only the percentage", () => {
    const rows = [row("SEM", null, null), row("PCT", null, "5.00"), row("REAIS", "0.10", "0.01")];

    expect(dayMovers(rows).map((r) => r.ticker)).toEqual(["REAIS", "PCT"]);
    expect(dayMovers(rows, null, 1)).toHaveLength(1);
  });

  it("compares dollars in reais when both currencies are together", () => {
    const rows = [
      row("REAIS", "300.00", "1.00"),
      { ...row("DOLAR", "100.00", "1.00"), currency: "USD" as const },
    ];

    expect(dayMovers(rows).map((r) => r.ticker)).toEqual(["REAIS", "DOLAR"]);
    expect(dayMovers(rows, "5.00").map((r) => r.ticker)).toEqual(["DOLAR", "REAIS"]);
  });
});
