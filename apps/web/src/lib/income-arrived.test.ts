import { describe, expect, it } from "vitest";

import { arrivedIncome, missingContribution } from "./income-arrived";

const flow = (month: string, income: string) => ({
  month,
  currency: "BRL" as const,
  income,
  expense: "100.00",
});
const summary = (income: string) => ({
  month: "2026-12",
  trend: [flow("2026-12", income)],
  closed: [flow("2026-10", "4000.00"), flow("2026-11", "6000.00")],
});
const plan = (planned: string | null, done: string) => [
  {
    currency: "BRL",
    months: [{ month: "2026-12", planned, done, stocks: done, holdings: "0.00" }],
  },
];

describe("o salário caiu", () => {
  it("vale a partir de metade da renda média", () => {
    expect(arrivedIncome(summary("2499.99"))).toBeNull();
    expect(arrivedIncome(summary("2500.00"))).toBe("2500.00");
  });

  it("sem mês fechado para comparar, não avisa", () => {
    expect(arrivedIncome({ ...summary("5000.00"), closed: [] })).toBeNull();
  });

  it("diz quanto falta do combinado e some quando cumpriu ou não há plano", () => {
    expect(missingContribution(plan("1000.00", "300.00"), "2026-12")).toEqual({
      missing: "700.00",
      out: null,
    });
    expect(missingContribution(plan("1000.00", "-400.00"), "2026-12")).toEqual({
      missing: "1400.00",
      out: "400.00",
    });
    expect(missingContribution(plan("1000.00", "1000.00"), "2026-12")).toBeNull();
    expect(missingContribution(plan(null, "0.00"), "2026-12")).toBeNull();
    expect(missingContribution(plan("1000.00", "0.00"), "2027-01")).toBeNull();
    expect(missingContribution([], "2026-12")).toBeNull();
  });
});
