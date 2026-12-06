import { describe, expect, it } from "vitest";

import { dollarEffect, dollarExposure, parseVariation } from "@/lib/dollar-exposure";

describe("dollarExposure", () => {
  it("converte o dólar pela cotação e diz a parte do total", () => {
    expect(dollarExposure("9000.00", "200.00", "5.00")).toEqual({
      exposure: "1000.00",
      total: "10000.00",
      share: "10.0",
    });
  });

  it("sem patrimônio não há parte", () => {
    expect(dollarExposure("0.00", "0.00", "5.00").share).toBeNull();
  });
});

describe("dollarEffect", () => {
  it("sobe e desce em reais, com vírgula ou ponto", () => {
    expect(dollarEffect("1000.00", "10")).toBe("100.00");
    expect(dollarEffect("1000.00", "-5,5")).toBe("-55.00");
    expect(dollarEffect("1000.00", "2.5")).toBe("25.00");
  });

  it("recusa texto, vazio e variação fora do razoável", () => {
    expect(dollarEffect("1000.00", "")).toBeNull();
    expect(dollarEffect("1000.00", "abc")).toBeNull();
    expect(dollarEffect("1000.00", "-95")).toBeNull();
    expect(dollarEffect("1000.00", "250")).toBeNull();
  });
});

describe("parseVariation", () => {
  it("guarda o sinal à parte", () => {
    expect(parseVariation("-10")).toEqual({ negative: true, pct: "10" });
  });
});
