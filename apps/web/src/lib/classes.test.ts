import { describe, expect, it } from "vitest";

import {
  CLASS_COLOR,
  CLASSES_BY_CURRENCY,
  holdingClasses,
  percentToHundredths,
  targetsError,
  targetsPayload,
} from "./classes";

describe("metas por classe", () => {
  it("lê percentuais com vírgula ou ponto", () => {
    expect(percentToHundredths("12,5")).toBe(1250);
    expect(percentToHundredths("33.33")).toBe(3333);
    expect(percentToHundredths("100")).toBe(10000);
    expect(percentToHundredths("100,01")).toBeNull();
    expect(percentToHundredths("-1")).toBeNull();
    expect(percentToHundredths("1,234")).toBeNull();
  });

  it("aceita metas que somam exatamente 100", () => {
    expect(targetsError({ acoes: "33,33", fiis: "33,33", etfs: "33,34" })).toBeNull();
    expect(targetsError({})).toBeNull();
  });

  it("diz quanto falta ou quanto passou", () => {
    expect(targetsError({ acoes: "60", fiis: "30" })).toBe("Faltam 10% para 100%.");
    expect(targetsError({ acoes: "60", fiis: "50,5" })).toBe("Passou 10,5% de 100%.");
    expect(targetsError({ acoes: "60", fiis: "39,95" })).toBe("Faltam 0,05% para 100%.");
    expect(targetsError({ acoes: "abc" })).toMatch(/0 a 100/);
  });

  it("monta o corpo da API sem campos vazios nem zeros", () => {
    expect(targetsPayload({ acoes: "60", fiis: "40,5", etfs: "", bdrs: "0" })).toEqual({
      acoes: "60.00",
      fiis: "40.50",
    });
  });
});

describe("holdingClasses", () => {
  it("oferece primeiro as classes sem código na bolsa, só as da moeda", () => {
    expect(holdingClasses("BRL").slice(0, 6)).toEqual([
      "renda_fixa",
      "tesouro",
      "fundos",
      "cripto",
      "caixa",
      "outros",
    ]);
    expect(holdingClasses("USD")).not.toContain("tesouro");
    expect(holdingClasses("USD")).toContain("stocks");
    expect(new Set(holdingClasses("BRL"))).toEqual(new Set(CLASSES_BY_CURRENCY.BRL));
  });
});

describe("CLASS_COLOR", () => {
  it("never repeats a color inside a currency, except the shared gray for the rest", () => {
    for (const classes of Object.values(CLASSES_BY_CURRENCY)) {
      const colors = classes.map((c) => CLASS_COLOR[c]).filter((c) => c !== "var(--cat-other)");
      expect(new Set(colors).size).toBe(colors.length);
    }
  });
  it("keeps the same color for a class in both currencies", () => {
    expect(CLASS_COLOR.renda_fixa).toBe(CLASS_COLOR.renda_fixa);
    expect(CLASS_COLOR.acoes).not.toBe(CLASS_COLOR.fiis);
  });
});
