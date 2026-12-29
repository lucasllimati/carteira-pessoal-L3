import { describe, expect, it } from "vitest";

import type { FinanceTransaction, InvestmentMatches } from "./api";
import { statusOf, waiting } from "./investment-matches";

const entry = (id: string, reconciled: boolean) => ({ id, reconciled }) as FinanceTransaction;

describe("investimentos e banco", () => {
  it("espera o OK só do que tem par e não foi conferido, sem repetir", () => {
    const income = { ticker: "A", pay_date: "2026-11-10", amount: "1.00", estimated: false };
    const darf = { period: "2026-10", amount: "9.00", due_date: "2026-11-30" };
    const data = {
      incomes: [
        { ...income, entry: entry("x", false) },
        { ...income, entry: entry("x", false) },
        { ...income, entry: entry("y", true) },
        { ...income, entry: null },
      ],
      darfs: [
        { ...darf, paid_on: null, entry: entry("d", true) },
        { ...darf, paid_on: "2026-11-30", entry: entry("e", true) },
      ],
    } as unknown as InvestmentMatches;
    expect(waiting(data)).toEqual(["x", "d"]);
  });

  it("diz a situação, com 5 dias de folga", () => {
    expect(statusOf({ reconciled: true }, "2026-11-10", "2026-11-10")).toBe("confirmed");
    expect(statusOf({ reconciled: false }, "2026-11-10", "2026-11-10")).toBe("found");
    expect(statusOf(null, "2026-11-10", "2026-11-15")).toBe("waiting");
    expect(statusOf(null, "2026-11-10", "2026-11-16")).toBe("missing");
  });
});
