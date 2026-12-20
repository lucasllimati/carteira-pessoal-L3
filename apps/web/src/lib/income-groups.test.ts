import { describe, expect, it } from "vitest";

import { groupText, partsText } from "./income-groups";

const money = (value: string) => `R$ ${value.replace(".", ",")}`;

describe("partsText", () => {
  it("lista os outros códigos do grupo com o valor de cada um", () => {
    const parts = [
      { ticker: "HGLG11", total: "30.00" },
      { ticker: "HGLG12", total: "1.00" },
      { ticker: "HGLG13", total: "8.40" },
    ];

    expect(partsText("HGLG11", parts, money)).toBe("Inclui HGLG12 (R$ 1,00) e HGLG13 (R$ 8,40)");
  });

  it("fica vazio sem outro código", () => {
    expect(partsText("ABCD11", [], money)).toBe("");
    expect(partsText("ABCD11", undefined, money)).toBe("");
  });
});

describe("groupText", () => {
  it("diz com quem o código conta e se foi automático", () => {
    expect(groupText({ ticker: "HGLG13", parent: "HGLG11", automatic: true })).toBe(
      "HGLG13 conta com HGLG11 (automático)",
    );
    expect(groupText({ ticker: "XPTO11", parent: "ABCD11", automatic: false })).toBe(
      "XPTO11 conta com ABCD11",
    );
    expect(groupText({ ticker: "HGLG13", parent: "HGLG13", automatic: false })).toBe(
      "HGLG13 fica separado",
    );
  });
});
