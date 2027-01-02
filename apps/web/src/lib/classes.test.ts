import { describe, expect, it } from "vitest";

import {
  CLASS_COLOR,
  CLASSES_BY_CURRENCY,
  formatHundredths,
  holdingClasses,
  percentToHundredths,
  splitHundredths,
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
  it("tells a class from its relative abroad, since both share the charts in reais", () => {
    const colors = Object.values(CLASS_COLOR).filter((c) => c !== "var(--cat-other)");
    expect(new Set(colors).size).toBe(colors.length);
    expect(CLASS_COLOR.stocks).toContain("var(--cat-1)");
  });
});

describe("formatHundredths", () => {
  it("escreve os centésimos no formato do campo, sem zero sobrando", () => {
    expect(formatHundredths(10000)).toBe("100");
    expect(formatHundredths(1050)).toBe("10,5");
    expect(formatHundredths(1005)).toBe("10,05");
    expect(formatHundredths(834)).toBe("8,34");
    expect(formatHundredths(0)).toBe("0");
    expect(formatHundredths(5)).toBe("0,05");
    expect(formatHundredths(10)).toBe("0,1");
    expect(formatHundredths(100)).toBe("1");
  });
});

describe("splitHundredths", () => {
  const big = (n: number) => BigInt(n);

  it("reparte 100% pelos pesos e os centésimos que sobram vão aos maiores restos", () => {
    expect(splitHundredths([big(1), big(1), big(1)])).toEqual([3334, 3333, 3333]);
    expect(splitHundredths([big(2), big(1)])).toEqual([6667, 3333]);
    expect(splitHundredths([big(3), big(1)])).toEqual([7500, 2500]);
  });

  it("dá 100% ao único ativo e 0 a quem não tem peso", () => {
    expect(splitHundredths([big(7)])).toEqual([10000]);
    expect(splitHundredths([big(0), big(5), big(0)])).toEqual([0, 10000, 0]);
  });

  it("sem nenhum peso positivo não há o que repartir", () => {
    expect(splitHundredths([])).toBeNull();
    expect(splitHundredths([big(0), big(0)])).toBeNull();
  });

  it("empate de resto fica com quem vem primeiro, e a soma é sempre 100%", () => {
    for (let count = 1; count <= 40; count++) {
      const shares = splitHundredths(Array.from({ length: count }, () => big(1)));
      expect(shares).not.toBeNull();
      const list = shares ?? [];
      expect(list.reduce((total, share) => total + share, 0)).toBe(10000);
      // Só há duas faixas (n e n+1) e as maiores vêm primeiro.
      expect(Math.max(...list) - Math.min(...list)).toBeLessThanOrEqual(1);
      expect([...list].sort((a, b) => b - a)).toEqual(list);
    }
  });

  it("pesos desiguais sempre somam 100% e cada parte erra menos de um centésimo", () => {
    const weights = [123456, 7, 98765, 3, 555, 1].map(big);
    const shares = splitHundredths(weights) ?? [];
    const total = weights.reduce((sum, w) => sum + w, BigInt(0));
    expect(shares.reduce((sum, share) => sum + share, 0)).toBe(10000);
    weights.forEach((weight, index) => {
      const exact = Number((weight * BigInt(10000) * BigInt(1000)) / total) / 1000;
      expect(Math.abs((shares[index] ?? 0) - exact)).toBeLessThan(1);
    });
  });

  it("aguenta pesos acima do inteiro seguro do JavaScript", () => {
    const huge = BigInt("90071992547409930000000");
    expect(splitHundredths([huge, huge])).toEqual([5000, 5000]);
  });
});
