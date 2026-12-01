import { describe, expect, it } from "vitest";

import { monthClose } from "./month-close";

describe("monthClose", () => {
  const base = {
    month: "2026-11",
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
