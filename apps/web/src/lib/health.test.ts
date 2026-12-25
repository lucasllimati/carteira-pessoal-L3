import { describe, expect, it } from "vitest";

import { criterionValue, healthScore, scoreLabel, type HealthInput } from "./health";

const month = (name: string, income: string, expense: string) => ({
  month: name,
  currency: "BRL" as const,
  income,
  expense,
});
const BASE: HealthInput = {
  finance: {
    month: "2026-12",
    closed: [month("2026-10", "5000.00", "4500.00"), month("2026-11", "5000.00", "4500.00")],
  },
  reserve: { current_value: "14500.00", locked_value: "1000.00" },
  loans: [{ next_payment: "750.00" }, { next_payment: null }],
  monthlyIncome: "450.00",
  positions: [
    { weight_pct: "35.00", asset_class: "acoes" },
    { weight_pct: "60.00", asset_class: "etfs" },
  ],
};
const points = (input: HealthInput) =>
  Object.fromEntries(healthScore(input).measured.map((item) => [item.key, item.points]));

describe("nota da saúde financeira", () => {
  it("dá os pontos de cada critério entre o pior e o alvo", () => {
    // Reserva 13.500 / 4.500 = 3 de 6 meses; sobra 10 de 20%; parcelas 15 de 30%;
    // proventos 10%; o maior ativo fora do ETF, 35% (metade do caminho entre 50 e 20).
    expect(points(BASE)).toEqual({
      reserve: 15,
      savings: 13,
      debt: 10,
      income: 2,
      concentration: 5,
    });
    expect(healthScore(BASE)).toMatchObject({ score: 45, next: "reserve", missing: [] });
  });

  it("não passa do máximo nem fica abaixo de zero", () => {
    const best = {
      ...BASE,
      finance: { month: "2026-12", closed: [month("2026-11", "10000.00", "1000.00")] },
      loans: [],
      monthlyIncome: "5000.00",
      positions: [{ weight_pct: "10.00", asset_class: "acoes" as const }],
    };
    const worst = {
      ...BASE,
      finance: { month: "2026-12", closed: [month("2026-11", "1000.00", "3000.00")] },
      reserve: { current_value: "0.00", locked_value: "0.00" },
      loans: [{ next_payment: "900.00" }],
      monthlyIncome: "0.00",
      positions: [{ weight_pct: "100.00", asset_class: "acoes" as const }],
    };

    expect(healthScore(best)).toMatchObject({ score: 100, next: null });
    expect(healthScore(worst).score).toBe(0);
  });

  it("mede sobre o que existe e diz o que falta", () => {
    const partial = healthScore({ ...BASE, positions: [], monthlyIncome: null });

    // 15 + 13 + 10 de 75 pontos possíveis.
    expect(partial.score).toBe(51);
    expect(partial.missing).toEqual(["income", "concentration"]);
  });

  it("com menos de três critérios, não dá nota", () => {
    const empty = healthScore({ ...BASE, finance: null });

    expect(empty.score).toBeNull();
    expect(empty.measured.map((item) => item.key)).toEqual(["concentration"]);
  });

  it("escreve o valor e a faixa em palavras", () => {
    const [reserve, savings] = healthScore(BASE).measured;

    expect(criterionValue(reserve)).toBe("3 meses");
    expect(criterionValue(savings)).toBe("10,0%");
    expect([80, 60, 40, 39].map(scoreLabel)).toEqual([
      "Muito boa",
      "Boa",
      "No caminho",
      "Pede atenção",
    ]);
  });
});
