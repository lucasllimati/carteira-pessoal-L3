import { describe, expect, it } from "vitest";

import { percentToHundredths, targetsError, targetsPayload } from "./classes";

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
