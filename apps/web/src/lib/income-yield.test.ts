import { describe, expect, it } from "vitest";

import {
  heldIncome,
  portfolioYield,
  portfolioYieldOnCost,
  upcomingByYear,
  yearOverYear,
} from "./income-yield";

const summary = (market: string | null, withoutQuote = 0) => ({
  market_value: market,
  positions_without_quote: withoutQuote,
});

describe("portfolioYield", () => {
  it("proventos de 12 meses ÷ valor de mercado de hoje", () => {
    expect(portfolioYield("1200.00", summary("20000.00"))).toBe("6.00");
  });

  it("sem cotação de todos os ativos, sem percentual", () => {
    expect(portfolioYield("1200.00", summary(null))).toBeNull();
    expect(portfolioYield("1200.00", summary("20000.00", 1))).toBeNull();
    expect(portfolioYield("1200.00", summary("0.00"))).toBeNull();
    expect(portfolioYield("1200.00", undefined)).toBeNull();
  });
});

describe("heldIncome", () => {
  it("soma só os proventos dos ativos que a carteira ainda tem", () => {
    const tickers = [
      { ticker: "ITSA4", current_12_months: "100.00" },
      { ticker: "PETR4", current_12_months: "50.00" }, // vendido: não entra no DY
      { ticker: "MXRF11", current_12_months: "20.00" },
    ];
    expect(heldIncome(tickers, ["ITSA4", "MXRF11"])).toBe("120.00");
    expect(heldIncome(tickers, [])).toBe("0.00");
  });
});

describe("portfolioYieldOnCost", () => {
  it("proventos dos ativos de hoje ÷ o custo deles", () => {
    expect(portfolioYieldOnCost("120.00", "2000.00")).toBe("6.00");
  });

  it("renda pequena perto do custo não vira 0,00%", () => {
    expect(portfolioYieldOnCost("571.00", "1400000.00")).toBe("0.04");
  });

  it("sem custo, sem percentual", () => {
    expect(portfolioYieldOnCost("120.00", "0.00")).toBeNull();
  });
});

const month = (m: string, amount: string) => ({ month: m, amount });

describe("yearOverYear", () => {
  const months = [
    month("2024-03", "100.00"),
    month("2024-11", "100.00"),
    month("2025-02", "150.00"),
    month("2025-12", "100.00"),
    month("2026-01", "90.00"),
    month("2026-02", "90.00"),
    month("2026-03", "50.00"),
  ];

  it("ano fechado contra o ano anterior inteiro", () => {
    const rows = yearOverYear(months, "2026-02-20");

    expect(rows.get("2025")).toEqual({ total: "250.00", change: "25.00", through: null });
    expect(rows.get("2024")).toEqual({ total: "200.00", change: null, through: null });
  });

  it("o ano de hoje contra os mesmos meses do ano anterior, até o último mês fechado", () => {
    // Em março: jan–fev de 2026 (180) contra jan–fev de 2025 (150); março não fechou.
    expect(yearOverYear(months, "2026-03-20").get("2026")).toEqual({
      total: "180.00",
      change: "20.00",
      through: 2,
    });
  });

  it("em janeiro ainda não há mês fechado para comparar", () => {
    expect(yearOverYear(months, "2026-01-31").get("2026")).toEqual({
      total: "0.00",
      change: null,
      through: 0,
    });
  });

  it("ano anterior sem provento não tem comparação", () => {
    expect(yearOverYear([month("2026-01", "10.00")], "2026-05-01").get("2026")?.change).toBeNull();
  });
});

it("separa por ano o que ainda vai cair", () => {
  const events = [
    { pay_date: "2026-03-10", amount: "10.00" }, // já caiu
    { pay_date: "2026-03-11", amount: "5.00" },
    { pay_date: "2026-12-30", amount: "2.50" },
    { pay_date: "2027-01-05", amount: "1.00" },
  ];
  expect([...upcomingByYear(events, "2026-03-10")]).toEqual([
    ["2026", "7.50"],
    ["2027", "1.00"],
  ]);
});
