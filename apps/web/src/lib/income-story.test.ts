import { describe, expect, it } from "vitest";

import { averageNote, estimatedNote, incomeStory } from "./income-story";

const NBSP = / /g;
const story = (...args: Parameters<typeof incomeStory>) =>
  incomeStory(...args)?.replace(NBSP, " ") ?? null;

const summary = (
  this_month: string,
  monthly_average: string,
  upcoming = "0.00",
  average_months = 12,
) => ({
  currency: "BRL" as const,
  this_month,
  monthly_average,
  average_months,
  upcoming,
});

describe("incomeStory", () => {
  it("compara o mês com a média e diz o que ainda vem", () => {
    expect(story(summary("150.00", "100.00", "40.00"), false)).toBe(
      "Este mês você recebeu R$ 150,00 de proventos, acima da média dos 12 meses fechados (R$ 100,00); ainda vêm R$ 40,00 com data marcada.",
    );
    expect(story(summary("80.00", "100.00"), false)).toBe(
      "Este mês você recebeu R$ 80,00 de proventos, abaixo da média dos 12 meses fechados (R$ 100,00).",
    );
  });

  it("com menos de 12 meses de histórico, diz quantos meses estão na média", () => {
    expect(story(summary("150.00", "100.00", "0.00", 5), false)).toBe(
      "Este mês você recebeu R$ 150,00 de proventos, acima da média de 5 meses fechados (R$ 100,00).",
    );
    expect(story(summary("100.00", "100.00", "0.00", 1), true)).toBe(
      "Este mês você recebeu proventos, igual à média de 1 mês fechado.",
    );
  });

  it("mês sem provento ainda", () => {
    expect(story(summary("0.00", "100.00", "40.00"), false)).toBe(
      "Nenhum provento caiu este mês ainda; ainda vêm R$ 40,00 com data marcada.",
    );
  });

  it("com valores ocultos, sem números", () => {
    expect(story(summary("150.00", "100.00", "40.00"), true)).toBe(
      "Este mês você recebeu proventos, acima da média dos 12 meses fechados; ainda vem mais com data marcada.",
    );
  });

  it("sem histórico nenhum, sem frase", () => {
    expect(story(summary("0.00", "0.00"), false)).toBeNull();
  });
});

describe("averageNote", () => {
  it("diz sobre quantos meses fechados é a média", () => {
    expect(averageNote(12)).toBe("12 meses fechados ÷ 12, sem o mês em curso");
    expect(averageNote(5)).toBe(
      "5 de 12 meses: conta desde o primeiro provento, sem o mês em curso",
    );
    expect(averageNote(0)).toBe("Começa no próximo mês: ainda não há mês fechado com proventos");
  });
});

describe("estimatedNote", () => {
  const money = (value: string) => `R$ ${value}`;

  it("só aparece quando parte do recebido é estimativa", () => {
    expect(estimatedNote("40.00", money)).toBe("dos quais R$ 40.00 estimados");
    expect(estimatedNote("0.00", money)).toBeNull();
  });
});
