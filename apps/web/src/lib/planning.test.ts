import { describe, expect, it } from "vitest";

import {
  duration,
  interest,
  monthlyRate,
  simulatorRates,
  rateUnits,
  realYearlyRate,
  targetForIncome,
} from "./planning";

describe("monthlyRate", () => {
  it("turns a yearly rate into the equivalent monthly one", () => {
    expect(monthlyRate("12")).toBe("0.94887929");
    expect(monthlyRate("0")).toBe("0.00000000");
  });
});

describe("juros do mês", () => {
  it("arredonda o meio centavo para o par", () => {
    const half = rateUnits("0.50000000");
    expect(interest(BigInt(100), half)).toBe(BigInt(0));
    expect(interest(BigInt(300), half)).toBe(BigInt(2));
  });
});

describe("duration", () => {
  it("escreve anos e meses", () => {
    expect(duration(14)).toBe("1 ano e 2 meses");
    expect(duration(0)).toBe("agora");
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
    ).toEqual({ yearly: "10,65", inflation: "4,87", source: "market", ipcaUntil: "2026-10" });
  });

  it("falls back to labelled examples without Banco Central data", () => {
    expect(simulatorRates(null)).toEqual({
      yearly: "10",
      inflation: "0",
      source: "example",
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
    expect(rates.source).toBe("cdi");
  });
});
