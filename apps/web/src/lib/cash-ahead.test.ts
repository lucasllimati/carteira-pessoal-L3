import { describe, expect, it } from "vitest";

import type { CashAhead } from "./api";
import { cashFixes } from "./cash-ahead";

const money = (value: string) => value;
const data = (over: Partial<CashAhead>): CashAhead => ({
  start: "10.00",
  days: [],
  short_on: "2026-12-28",
  missing: "100.00",
  saved: "0.00",
  owed: "0.00",
  ...over,
});

describe("o que resolveria a falta", () => {
  it("sem falta, não sugere nada", () => {
    expect(cashFixes(data({ short_on: null, owed: "50.00" }), money)).toEqual([]);
  });

  it("diz se cobre tudo ou só uma parte", () => {
    const [saved, owed, move] = cashFixes(data({ saved: "100.00", owed: "99.99" }), money);
    expect(saved.text).toBe("Tirar 100.00 da poupança, onde há 100.00.");
    expect(owed.text).toContain("uma parte da falta");
    expect(owed.tab).toBe("receivables");
    expect(move.text).toContain("Mudar o dia");
    expect(cashFixes(data({}), money)).toHaveLength(1);
  });
});
