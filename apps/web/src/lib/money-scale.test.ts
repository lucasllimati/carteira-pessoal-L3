import { describe, expect, it } from "vitest";

import { moneyScale } from "./money-scale";

describe("moneyScale", () => {
  it("valores longe do zero: começa perto do menor, em passos redondos", () => {
    const scale = moneyScale([95_000, 103_000, 130_300]);
    expect(scale.ticks).toEqual([90_000, 100_000, 110_000, 120_000, 130_000, 140_000]);
    expect(scale.fromZero).toBe(false);
  });

  it("valores que vêm de perto do zero: começa no zero", () => {
    expect(moneyScale([500, 60_000, 100_000])).toEqual({
      low: 0,
      high: 100_000,
      ticks: [0, 20_000, 40_000, 60_000, 80_000, 100_000],
      fromZero: true,
    });
  });

  it("todos os valores cabem entre as pontas", () => {
    for (const values of [[100], [99.9, 100.1], [7, 13], [0.01], [123_456.78, 987_654.32]]) {
      const { low, high } = moneyScale(values);
      expect(low).toBeLessThanOrEqual(Math.min(...values));
      expect(high).toBeGreaterThanOrEqual(Math.max(...values));
      expect(high).toBeGreaterThan(low);
    }
  });

  it("sem valor nenhum, um eixo que não quebra", () => {
    expect(moneyScale([0, 0])).toEqual({ low: 0, high: 1, ticks: [0, 1], fromZero: true });
  });
});
