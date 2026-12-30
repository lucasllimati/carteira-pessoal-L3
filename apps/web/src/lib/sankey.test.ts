import { expect, it } from "vitest";

import { sankey } from "./sankey";

const position = (ticker: string, asset_class: "acoes" | "fiis", market_value: string) => ({
  ticker,
  asset_class,
  market_value,
  total_cost: market_value,
  currency: "BRL" as const,
  custom_class: null,
  broker_split: [],
});
const profile = (sector: string) => ({ sector, segment: null, manager: null });
const input = {
  currency: "BRL" as const,
  positions: [
    position("ITSA4", "acoes", "600.00"),
    position("PETR4", "acoes", "300.00"),
    position("MXRF11", "fiis", "100.00"),
  ],
  holdings: [],
  profiles: { ITSA4: profile("Bancos"), PETR4: profile("Petróleo"), MXRF11: profile("Papel") },
};

it("cada nível soma o total e cada faixa sai e chega com a mesma grossura", () => {
  const { levels, links } = sankey(input, "setor");
  expect(levels.map((nodes) => nodes.map((n) => n.label))).toEqual([
    ["Ações", "FIIs"],
    ["Bancos", "Petróleo", "Papel"],
    ["ITSA4", "PETR4", "MXRF11"],
  ]);
  expect(levels[0].map((n) => n.amount)).toEqual(["900.00", "100.00"]);
  for (const link of links.flat())
    expect(link.from.bottom - link.from.top).toBeCloseTo(link.to.bottom - link.to.top);
  for (const nodes of levels) {
    const last = nodes.at(-1)!;
    expect(last.top + last.height).toBeLessThanOrEqual(100.001);
  }
});

it("quem passa de dez vira Outros, sem perder valor", () => {
  const many = Array.from({ length: 14 }, (_, i) => position(`AAAA${i}`, "acoes", "10.00"));
  const { levels } = sankey({ ...input, positions: many }, "setor");
  expect(levels[2]).toHaveLength(10);
  expect(levels[2].find((n) => n.label === "Outros")?.amount).toBe("50.00");
});

it("sem nada investido, não há diagrama", () => {
  expect(sankey({ ...input, positions: [] }, "segmento")).toEqual({ levels: [], links: [] });
});
