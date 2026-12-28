import { describe, expect, it } from "vitest";

import { meanOf, monthAverages, moreOrLess } from "./month-average";

const flow = (month: string, income: string, expense: string) => ({
  month,
  currency: "BRL" as const,
  income,
  expense,
});
const money = (value: string) => `R$ ${value}`;

describe("o mês contra a média", () => {
  it("usa só os meses anteriores com movimento", () => {
    const found = monthAverages({
      month: "2026-11",
      trend: [
        flow("2026-08", "0.00", "0.00"),
        flow("2026-09", "4000.00", "3000.00"),
        flow("2026-10", "6000.00", "3000.00"),
        flow("2026-11", "5000.00", "3500.00"),
        flow("2026-12", "9999.00", "9999.00"),
      ],
      incomeOf: (month) => (month === "2026-11" ? "30.00" : "20.00"),
    });
    expect(found?.months).toBe(2);
    expect(found?.rows).toEqual([
      { label: "Entrou", now: "5000.00", mean: "5000.00", diff: "0.00" },
      { label: "Saiu", now: "3500.00", mean: "3000.00", diff: "500.00" },
      { label: "Sobrou", now: "1500.00", mean: "2000.00", diff: "-500.00" },
      { label: "Proventos", now: "30.00", mean: "20.00", diff: "10.00" },
    ]);
  });

  it("não compara com um mês só nem sem o mês na série", () => {
    const trend = [flow("2026-10", "1.00", "1.00"), flow("2026-11", "1.00", "1.00")];
    expect(monthAverages({ month: "2026-11", trend, incomeOf: () => "0.00" })).toBeNull();
    expect(monthAverages({ month: "2026-12", trend, incomeOf: () => "0.00" })).toBeNull();
    expect(meanOf(["1.00"])).toBeNull();
  });

  it("traz o mesmo mês do ano passado, se houve movimento", () => {
    const trend = ["2026-09", "2026-10", "2026-11"].map((m) => flow(m, "5.00", "3.00"));
    const past = (closed: ReturnType<typeof flow>[]) =>
      monthAverages({ month: "2026-11", trend, closed, incomeOf: () => "1.00" })?.yearAgo;
    expect(past([flow("2025-11", "4.00", "1.00")])).toEqual({
      month: "2025-11",
      values: ["4.00", "1.00", "3.00", "1.00"],
    });
    expect(past([flow("2025-11", "0.00", "0.00")])).toBeNull();
  });

  it("diz a diferença em palavras", () => {
    expect(moreOrLess("10.00", money)).toBe("R$ 10.00 a mais");
    expect(moreOrLess("-10.00", money)).toBe("R$ 10.00 a menos");
    expect(moreOrLess("0.00", money)).toBeNull();
  });
});
