import { describe, expect, it } from "vitest";

import { yearAgo } from "./year-ago";

const point = (month: string, total: string) => ({
  month,
  total,
  invested: total,
  holdings: "0.00",
  accounts: "0.00",
  cards: "0.00",
});
const flow = (month: string, income: string, expense: string) => ({
  month,
  currency: "BRL" as const,
  income,
  expense,
});
const INPUT = {
  month: "2026-12",
  history: [point("2025-12", "100000.00"), point("2026-12", "125000.00")],
  income: [
    { month: "2025-06", currency: "BRL" as const, amount: "1200.00" },
    { month: "2026-06", currency: "BRL" as const, amount: "2400.00" },
    { month: "2026-12", currency: "BRL" as const, amount: "999.00" }, // o mês em curso não conta
    { month: "2026-06", currency: "USD" as const, amount: "500.00" },
  ],
  closed: [flow("2026-11", "10000.00", "7000.00")],
  closedBefore: [flow("2025-11", "10000.00", "8000.00")],
};

describe("yearAgo", () => {
  it("põe lado a lado patrimônio, proventos por mês e poupança", () => {
    expect(yearAgo(INPUT)).toEqual([
      {
        key: "net_worth",
        kind: "money",
        then: "100000.00",
        now: "125000.00",
        change: "25000.00",
        changePct: "25.0",
      },
      {
        key: "income",
        kind: "money",
        then: "100.00",
        now: "200.00",
        change: "100.00",
        changePct: "100.0",
      },
      {
        key: "savings",
        kind: "percent",
        then: "20.0",
        now: "30.0",
        change: "10.0",
        changePct: null,
      },
    ]);
  });

  it("deixa de fora o que não tem dado nas duas pontas", () => {
    expect(
      yearAgo({ ...INPUT, history: [point("2026-12", "1.00")], closedBefore: [] }),
    ).toHaveLength(1);
    expect(yearAgo({ ...INPUT, income: [], history: [], closed: [] })).toEqual([]);
  });

  it("sem percentual quando o começo era dívida", () => {
    const history = [point("2025-12", "-5000.00"), point("2026-12", "1000.00")];
    expect(yearAgo({ ...INPUT, history })[0]).toMatchObject({ change: "6000.00", changePct: null });
  });
});
