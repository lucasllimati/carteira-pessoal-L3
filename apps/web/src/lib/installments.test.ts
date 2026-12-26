import { describe, expect, it } from "vitest";

import { compareInstallments, type InstallmentInput } from "./installments";

const INPUT: InstallmentInput = {
  cash: "1000.00",
  each: "100.00",
  count: 10,
  monthlyPct: "1",
  firstNow: false,
};
const compare = (over: Partial<InstallmentInput> = {}) =>
  compareInstallments({ ...INPUT, ...over });

describe("compareInstallments", () => {
  it("sem juros e com o dinheiro rendendo, parcelar sai mais barato", () => {
    // 100 × (1 − 1,01^-10) ÷ 0,01 = 947,13.
    expect(compare()).toEqual({
      total: "1000.00",
      presentCost: "947.13",
      difference: "52.87",
      better: "installments",
      hiddenPct: null,
    });
  });

  it("com desconto à vista, mostra os juros escondidos", () => {
    const found = compare({ cash: "900.00" });
    expect(found?.better).toBe("cash");
    expect(found?.hiddenPct).toBe("1.96");
  });

  it("a primeira parcela na compra vale o valor cheio", () => {
    expect(compare({ firstNow: true })?.presentCost).toBe("956.60");
  });

  it("sem rendimento e sem desconto, dá no mesmo", () => {
    expect(compare({ monthlyPct: "0" })?.better).toBe("same");
  });

  it("campo zerado ou parcelas demais não calculam", () => {
    expect(compare({ cash: "0" })).toBeNull();
    expect(compare({ count: 121 })).toBeNull();
    expect(compare({ count: 1.5 })).toBeNull();
  });
});
