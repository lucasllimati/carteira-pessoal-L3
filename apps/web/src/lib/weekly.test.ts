import { describe, expect, it } from "vitest";

import { weekIncome, weekStart, weekStory } from "./weekly";

const row = (ticker: string, gain: string, income = "0.00") => ({
  ticker,
  asset_class: "acoes" as const,
  start: "0.00",
  end: "0.00",
  money_in: "0.00",
  income,
  gain,
});
const story = (more: Partial<Parameters<typeof weekStory>[0]> = {}) =>
  weekStory({
    assets: [row("ITSA4", "120.00", "20.00"), row("PETR4", "-50.00")],
    currency: "BRL",
    quotes: true,
    belowCeiling: 0,
    hidden: false,
    ...more,
  })?.replace(/\u00a0/g, " ");

describe("weekStory", () => {
  it("conta o ganho com os proventos e os ativos no teto", () => {
    expect(story({ belowCeiling: 2 })).toBe(
      "Nos últimos 7 dias, sua carteira na bolsa ganhou R$ 70,00, já com R$ 20,00 de proventos; 2 ativos estão no preço teto ou abaixo.",
    );
  });

  it("perda e semana parada", () => {
    expect(story({ assets: [row("PETR4", "-50.00")] })).toBe(
      "Nos últimos 7 dias, sua carteira na bolsa perdeu R$ 50,00.",
    );
    expect(story({ assets: [row("PETR4", "0.00")] })).toContain("ficou estável");
  });

  it("com uma classe escolhida, não fala da carteira inteira", () => {
    expect(story({ oneClass: true })).toContain("essa classe ganhou R$ 70,00");
    expect(story({ oneClass: true, assets: [row("PETR4", "0.00")] })).toContain(
      "essa classe ficou estável",
    );
  });

  it("sem cotações fala só dos proventos: o ganho seria pelo custo", () => {
    expect(story({ quotes: false, belowCeiling: 3 })).toBe(
      "Nos últimos 7 dias, você recebeu R$ 20,00 de proventos.",
    );
    expect(story({ quotes: false, assets: [row("PETR4", "0.00")] })).toContain(
      "não caiu nenhum provento",
    );
  });

  it("com valores ocultos, nenhum valor nem contagem", () => {
    const text = story({ hidden: true, belowCeiling: 2 });

    expect(text).toBe(
      "Nos últimos 7 dias, sua carteira na bolsa ganhou, já com proventos; há ativos no preço teto ou abaixo.",
    );
  });

  it("sem ativos não há frase", () => {
    expect(story({ assets: [] })).toBeUndefined();
  });
});

describe("weekIncome", () => {
  const assets = [
    row("BBAS3", "0.00", "5.00"),
    row("ITSA4", "0.00", "20.00"),
    row("PETR4", "9.00"),
  ];

  it("soma e lista só quem pagou, do maior para o menor", () => {
    expect(weekIncome(assets)).toEqual({
      total: "25.00",
      items: [
        { ticker: "ITSA4", amount: "20.00" },
        { ticker: "BBAS3", amount: "5.00" },
      ],
    });
  });

  it("com valores ocultos, a ordem é a do código", () => {
    expect(weekIncome(assets, true).items.map((i) => i.ticker)).toEqual(["BBAS3", "ITSA4"]);
  });
});

it("a semana começa 7 dias antes, também na virada do ano", () => {
  expect(weekStart("2026-12-16")).toBe("2026-12-09");
  expect(weekStart("2027-01-03")).toBe("2026-12-27");
});
