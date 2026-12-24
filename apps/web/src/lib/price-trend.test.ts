import { describe, expect, it } from "vitest";

import { periodLabel, sparkPoints, trendGapText } from "./price-trend";

const points = (...values: string[]) => values.map((close) => ({ close }));

describe("sparkPoints", () => {
  it("vai de ponta a ponta, com o maior preço em cima e folga para o traço", () => {
    expect(sparkPoints(points("10", "20", "15"), 84, 24)).toBe("2.0,22.0 42.0,2.0 82.0,12.0");
  });

  it("preço parado é uma linha no meio, e um ponto só não vira linha", () => {
    expect(sparkPoints(points("10", "10"), 84, 24)).toBe("2.0,12.0 82.0,12.0");
    expect(sparkPoints(points("10"), 84, 24)).toBeNull();
    expect(sparkPoints([], 84, 24)).toBeNull();
  });
});

describe("textos", () => {
  it("chama 365 dias de 12 meses e explica a falta do número", () => {
    expect(periodLabel(365)).toBe("12 meses");
    expect(periodLabel(7)).toBe("7 dias");
    expect(trendGapText("possible_split")).toContain("desdobramento");
  });
});
