import { describe, expect, it } from "vitest";

import {
  monthlyRate,
  reachedText,
  simulate,
  simulatorRates,
  simulatorInputErrors,
  realYearlyRate,
  targetForIncome,
} from "./planning";

describe("monthlyRate", () => {
  it("turns a yearly rate into the equivalent monthly one", () => {
    expect(monthlyRate("12")).toBe("0.94887929");
    expect(monthlyRate("0")).toBe("0.00000000");
  });
});

describe("simulate", () => {
  it("adds the monthly contribution after each month's yield, in cents", () => {
    const result = simulate({
      start: "1000.00",
      monthly: "100.00",
      monthlyRatePct: "1.00000000",
      target: null,
      months: 2,
    });

    // 1000 → 1010 + 100 = 1110 → 1121,10 + 100 = 1221,10
    expect(result.points.map((p) => p.balance)).toEqual(["1000.00", "1110.00", "1221.10"]);
    expect(result.points.at(-1)?.contributed).toBe("1200.00");
  });

  it("says in which month the target is reached", () => {
    const result = simulate({
      start: "0.00",
      monthly: "500.00",
      monthlyRatePct: "0",
      target: "1600.00",
      months: 600,
    });

    expect(result.reachedAt).toBe(4);
    expect(result.points).toHaveLength(5);
  });

  it("is null when the target is not reached within the horizon", () => {
    const result = simulate({
      start: "0.00",
      monthly: "0.00",
      monthlyRatePct: "0",
      target: "10.00",
      months: 12,
    });

    expect(result.reachedAt).toBeNull();
    expect(result.points).toHaveLength(13);
  });

  it("is reached at month 0 when the start already covers the target", () => {
    expect(
      simulate({
        start: "50.00",
        monthly: "0.00",
        monthlyRatePct: "0",
        target: "10.00",
        months: 12,
      }).reachedAt,
    ).toBe(0);
  });
});

describe("simulate rounding", () => {
  it("rounds a half cent of interest to the even cent", () => {
    // 0,50 a 1% = 0,005 → 0,00 (par); 1,50 a 1% = 0,015 → 0,02 (par)
    const low = simulate({
      start: "0.50",
      monthly: "0.00",
      monthlyRatePct: "1",
      target: null,
      months: 1,
    });
    const high = simulate({
      start: "1.50",
      monthly: "0.00",
      monthlyRatePct: "1",
      target: null,
      months: 1,
    });
    expect([low.points[1].balance, high.points[1].balance]).toEqual(["0.50", "1.52"]);
  });
});

describe("simulatorInputErrors", () => {
  it("names each field that is missing, negative or out of range", () => {
    expect(
      simulatorInputErrors({ start: "abc", monthly: "-1", yearly: "5000", target: "1e30" }),
    ).toEqual({
      start: "Informe um valor (use vírgula para os centavos, como 10,50).",
      monthly: "Informe um valor (use vírgula para os centavos, como 10,50).",
      yearly: "Use uma taxa entre 0% e 1.000% ao ano.",
      target: "Informe um valor (use vírgula para os centavos, como 10,50).",
    });
    expect(
      simulatorInputErrors({
        start: "100",
        monthly: "10",
        yearly: "10,5",
        target: "99999999999999",
      }),
    ).toEqual({
      target: "Use até R$ 10 trilhões.",
    });
  });
});

describe("reachedText", () => {
  it("says the target is already there at month 0", () => {
    expect(reachedText(0)).toBe("Você já tem o valor da meta.");
    expect(reachedText(null)).toBe("Em 50 anos você não chega à meta com esses números.");
    expect(reachedText(14)).toBe("Você chega à meta em 1 ano e 2 meses");
  });
});

describe("realYearlyRate", () => {
  it("desconta a inflação da rentabilidade (não é subtração simples)", () => {
    expect(realYearlyRate("10", "0")).toBe("10.00000000");
    expect(realYearlyRate("15.5", "5")).toBe("10.00000000");
    expect(realYearlyRate("4", "5")).toBe("-0.95238095");
  });
});

describe("targetForIncome", () => {
  it("é o patrimônio cujo rendimento do mês paga a renda, arredondado para cima", () => {
    expect(targetForIncome("1000.00", "1.00000000")).toBe("100000.00");
    expect(targetForIncome("100.00", "0.30000000")).toBe("33333.34");
  });

  it("sem rendimento acima da inflação não há meta possível", () => {
    expect(targetForIncome("1000.00", "0.00000000")).toBeNull();
    expect(targetForIncome("1000.00", "-0.10000000")).toBeNull();
  });
});

describe("simulatorRates", () => {
  it("starts from the recent CDI and the 12-month IPCA", () => {
    expect(
      simulatorRates({
        cdi_annual_pct: "10.65",
        ipca_12m_pct: "4.87",
        ipca_until: "2026-10",
      }),
    ).toEqual({ yearly: "10,65", inflation: "4,87", fromMarket: true, ipcaUntil: "2026-10" });
  });

  it("falls back to labelled examples without Banco Central data", () => {
    expect(simulatorRates(null)).toEqual({
      yearly: "10",
      inflation: "0",
      fromMarket: false,
      ipcaUntil: null,
    });
  });

  it("uses only what came: CDI without IPCA keeps inflation at zero", () => {
    const rates = simulatorRates({
      cdi_annual_pct: "10.65",
      ipca_12m_pct: null,
      ipca_until: null,
    });
    expect(rates.yearly).toBe("10,65");
    expect(rates.inflation).toBe("0");
    expect(rates.fromMarket).toBe(false);
  });
});
