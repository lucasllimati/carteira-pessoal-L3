import { describe, expect, it } from "vitest";

import { incomeStory } from "./income-story";

const NBSP = / /g;
const story = (...args: Parameters<typeof incomeStory>) =>
  incomeStory(...args)?.replace(NBSP, " ") ?? null;

const summary = (this_month: string, monthly_average: string, upcoming = "0.00") => ({
  currency: "BRL" as const,
  this_month,
  monthly_average,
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
