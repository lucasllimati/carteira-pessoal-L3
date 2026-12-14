import { describe, expect, it } from "vitest";

import { overviewStory as story } from "./overview-story";

// O `Intl` põe um espaço especial depois do "R$".
const overviewStory = (input: Parameters<typeof story>[0]) =>
  story(input)?.replace(/\u00a0/g, " ") ?? null;

const month = (pct: string | null, cdi: string | null) => ({
  gain: "0.00",
  income: "0.00",
  pct,
  cdi,
});

describe("overviewStory", () => {
  it("conta o mês, os proventos e os ativos abaixo do teto numa frase", () => {
    expect(
      overviewStory({
        month: month("1.83", "0.91"),
        incomeThisMonth: "146.00",
        belowCeiling: 2,
        currency: "BRL",
        hidden: false,
      }),
    ).toBe(
      "Sua carteira na bolsa subiu 1,83% este mês, acima do CDI (0,91%); você recebeu R$ 146,00 de proventos; 2 ativos estão no preço teto ou abaixo.",
    );
  });

  it("queda abaixo do CDI e um ativo só", () => {
    expect(
      overviewStory({
        month: month("-0.40", "0.91"),
        incomeThisMonth: "0.00",
        belowCeiling: 1,
        currency: "BRL",
        hidden: false,
      }),
    ).toBe(
      "Sua carteira na bolsa caiu 0,40% este mês, abaixo do CDI (0,91%); 1 ativo está no preço teto ou abaixo.",
    );
  });

  it("sem rentabilidade, começa pelos proventos", () => {
    expect(
      overviewStory({
        month: null,
        incomeThisMonth: "50.00",
        belowCeiling: 0,
        currency: "BRL",
        hidden: false,
      }),
    ).toBe("Você recebeu R$ 50,00 de proventos este mês.");
  });

  it("valores ocultos não aparecem na frase", () => {
    const text = overviewStory({
      month: month("1.83", null),
      incomeThisMonth: "146.00",
      belowCeiling: 2,
      currency: "BRL",
      hidden: true,
    });

    expect(text).not.toMatch(/\d/);
    expect(text).toContain("Sua carteira na bolsa subiu");
    expect(text).toContain("há ativos no preço teto ou abaixo");
  });

  it("nada a contar, sem frase", () => {
    expect(
      overviewStory({
        month: null,
        incomeThisMonth: null,
        belowCeiling: 0,
        currency: "BRL",
        hidden: false,
      }),
    ).toBeNull();
  });
});
