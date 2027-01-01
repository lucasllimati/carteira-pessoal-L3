import { describe, expect, it } from "vitest";

import { basketChange, itemChange, ownText, pctText } from "./price-inflation";

describe("inflação dos preços", () => {
  it("compara o bolso da pessoa com o país em palavras", () => {
    expect(ownText("5.90", "4.82")).toContain("1,1 pontos a mais");
    expect(ownText("3.82", "4.82")).toContain("1 ponto a menos");
    expect(ownText("4.83", "4.82")).toContain("igual à média");
    expect(pctText("-0.30")).toBe("-0,3%");
  });

  it("a cesta só tem 12 meses depois de um ano", () => {
    const points = (values: number[]) =>
      values.map((index, i) => ({ month: `m${i}`, index: String(index), cost: "1" }));
    expect(basketChange(points([100]))).toEqual({ total: 0, year: null });
    expect(basketChange(points([100, 104]))).toEqual({ total: 4, year: null });
    const long = basketChange(points([100, 110, ...Array(12).fill(121)]));
    expect(long.total).toBe(21);
    expect(long.year).toBeCloseTo(10);
  });

  it("um produto muda do primeiro para o último preço", () => {
    const item = (prices: string[]) => ({
      name: "Arroz",
      quantity: "1",
      prices: prices.map((price, i) => ({ id: String(i), on_date: "2026-01-01", price })),
    });
    expect(itemChange(item(["20.00"]))).toBeNull();
    expect(itemChange(item(["20.00", "30.00", "25.00"]))).toBeCloseTo(25);
  });
});
