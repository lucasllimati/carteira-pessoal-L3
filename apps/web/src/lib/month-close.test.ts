import { describe, expect, it } from "vitest";

import { monthClose } from "./month-close";

describe("monthClose", () => {
  const base = {
    month: "2026-11",
    today: "2026-12-01",
    history: [
      {
        month: "2026-10",
        currency: "BRL" as const,
        bought: "500.00",
        sold: "0.00",
        invested: "9500.00",
      },
      {
        month: "2026-11",
        currency: "BRL" as const,
        bought: "1200.00",
        sold: "200.00",
        invested: "10500.00",
      },
      {
        month: "2026-11",
        currency: "USD" as const,
        bought: "50.00",
        sold: "0.00",
        invested: "50.00",
      },
    ],
    income: [
      { pay_date: "2026-11-14", ticker: "TAEE11", amount: "52.80", currency: "BRL" as const },
      { pay_date: "2026-11-30", ticker: "HGLG11", amount: "22.00", currency: "BRL" as const },
      { pay_date: "2026-10-31", ticker: "HGLG11", amount: "22.00", currency: "BRL" as const },
      { pay_date: "2026-11-20", ticker: "VOO", amount: "1.10", currency: "USD" as const },
    ],
    trend: [
      { month: "2026-11", currency: "BRL" as const, income: "5000.00", expense: "3500.00" },
      { month: "2026-10", currency: "BRL" as const, income: "5000.00", expense: "5200.00" },
    ],
  };

  it("brings the month's contributions, income and leftover in reais", () => {
    const close = monthClose(base);

    expect(close).toEqual({
      bought: "1200.00",
      sold: "200.00",
      netContribution: "1000.00",
      invested: "10500.00",
      income: "74.80",
      estimated: "0.00",
      before: { earned: "5000.00", spent: "5200.00", income: "22.00" },
      incomeByTicker: [
        { ticker: "TAEE11", amount: "52.80" },
        { ticker: "HGLG11", amount: "22.00" },
      ],
      earned: "5000.00",
      spent: "3500.00",
      leftover: "1500.00",
      savingsRate: "30.0",
      investedOfLeftover: "66.7",
    });
  });

  it("leaves the finance part empty without Finanças data for the month", () => {
    const close = monthClose({ ...base, month: "2026-09", trend: [] });

    expect([close.earned, close.leftover, close.savingsRate]).toEqual([null, null, null]);
    expect(close.bought).toBe("0.00");
  });
});

describe("monthClose edges", () => {
  const flows = (bought: string, sold: string) => [
    { month: "2026-11", currency: "BRL" as const, bought, sold, invested: "100.00" },
  ];

  it("leaves out income still to be paid", () => {
    const close = monthClose({
      month: "2026-11",
      today: "2026-11-20",
      history: flows("0.00", "0.00"),
      income: [
        { pay_date: "2026-11-14", ticker: "A", amount: "10.00", currency: "BRL" as const },
        { pay_date: "2026-11-25", ticker: "B", amount: "99.00", currency: "BRL" as const },
      ],
      trend: [],
    });
    expect(close.income).toBe("10.00");
    expect(close.incomeByTicker.map((i) => i.ticker)).toEqual(["A"]);
  });

  it("does not say a share of the leftover became a contribution when more was sold", () => {
    const close = monthClose({
      month: "2026-11",
      today: "2026-12-01",
      history: flows("100.00", "300.00"),
      income: [],
      trend: [{ month: "2026-11", currency: "BRL" as const, income: "1000.00", expense: "500.00" }],
    });
    expect(close.netContribution).toBe("-200.00");
    expect(close.investedOfLeftover).toBeNull();
  });

  it("has a negative leftover and rate when more went out than came in", () => {
    const close = monthClose({
      month: "2026-11",
      today: "2026-12-01",
      history: [],
      income: [],
      trend: [
        { month: "2026-11", currency: "BRL" as const, income: "1000.00", expense: "1200.00" },
      ],
    });
    expect([close.leftover, close.savingsRate, close.investedOfLeftover]).toEqual([
      "-200.00",
      "-20.0",
      null,
    ]);
  });

  it("has no savings rate without income", () => {
    const close = monthClose({
      month: "2026-11",
      today: "2026-12-01",
      history: [],
      income: [],
      trend: [{ month: "2026-11", currency: "BRL" as const, income: "0.00", expense: "50.00" }],
    });
    expect(close.savingsRate).toBeNull();
  });
});

describe("monthClose estimates and comparison", () => {
  const paid = (pay_date: string, source: string) => ({
    pay_date,
    ticker: "ITSA4",
    amount: "10.00",
    currency: "BRL" as const,
    source,
  });

  it("says how much of the income is only estimated", () => {
    const close = monthClose({
      month: "2026-11",
      today: "2026-12-01",
      history: [],
      trend: [],
      income: [paid("2026-11-05", "auto"), paid("2026-11-06", "import")],
    });

    expect(close.estimated).toBe("10.00");
    expect(close.before).toBeNull();
  });
});
