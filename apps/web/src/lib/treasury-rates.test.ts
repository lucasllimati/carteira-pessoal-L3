import { describe, expect, it } from "vitest";

import type { TreasuryRate } from "./api";
import { rateMove, ratesIn, rateText, withPremium } from "./treasury-rates";

const bond = (code: string, maturity: string): TreasuryRate => ({
  bond: code,
  name: `${code} ${maturity}`,
  maturity,
  rate: "7.00",
  price: "1.00",
  last_month: null,
  last_year: null,
  history: [],
});

describe("taxas do Tesouro", () => {
  it("separa por tipo, do vencimento mais perto ao mais longe", () => {
    const items = [
      bond("ipca", "2040-08-15"),
      bond("ipca", "2035-05-15"),
      bond("educa_mais", "2030-12-15"),
      bond("prefixado_juros", "2033-01-01"),
    ];
    expect(ratesIn(items, "ipca").map((i) => i.maturity)).toEqual(["2035-05-15", "2040-08-15"]);
    expect(ratesIn(items, "future")).toHaveLength(1);
    expect(ratesIn(items, "coupon")).toHaveLength(1);
    expect(ratesIn(items, "selic")).toEqual([]);
  });

  it("escreve o índice junto da taxa e a mudança em pontos", () => {
    expect(rateText("ipca", "7.41")).toBe("IPCA + 7,41%");
    expect(rateText("prefixado", "13.35")).toBe("13,35%");
    expect(rateMove("7.41", "7.44")).toBe("-0,03");
    expect(rateMove("7.41", null)).toBeNull();
  });

  it("soma o prêmio sem erro de arredondamento", () => {
    expect(withPremium("7.41", "3")).toBe("10,41");
    expect(withPremium("7.1", "0,2")).toBe("7,30");
    expect(withPremium("7.41", "")).toBeNull();
  });
});
