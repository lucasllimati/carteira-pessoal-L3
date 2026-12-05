import { describe, expect, it } from "vitest";

import type { ClassSlice, Position } from "./api";
import { concentration, parseLimit } from "./concentration";

const position = (ticker: string, weight: string, currency = "BRL") =>
  ({ ticker, weight_pct: weight, currency }) as Position;
const slice = (asset_class: string, weight: string, currency = "BRL") =>
  ({ asset_class, weight_pct: weight, currency }) as ClassSlice;

describe("concentration", () => {
  const positions = [
    position("AAAA3", "35.5"),
    position("BBBB3", "20"),
    position("CCCC", "90", "USD"),
  ];
  const classes = [slice("acoes", "55.5"), slice("fiis", "44.5")];

  it("aponta só o que passa do limite, do maior para o menor, na moeda escolhida", () => {
    const result = concentration(positions, classes, "BRL", { asset: "20", class: "40" });

    expect(result.assets.map((a) => a.key)).toEqual(["AAAA3"]);
    expect(result.classes.map((c) => c.key)).toEqual(["acoes", "fiis"]);
  });

  it("sem limite definido não aponta nada", () => {
    const result = concentration(positions, classes, "BRL", { asset: null, class: null });

    expect([result.assets, result.classes]).toEqual([[], []]);
  });
});

describe("parseLimit", () => {
  it("aceita de 1 a 100 com vírgula e recusa o resto", () => {
    expect(["12,5", "100", "0", "101", "-3", "abc", ""].map(parseLimit)).toEqual([
      "12.5",
      "100",
      null,
      null,
      null,
      null,
      null,
    ]);
  });
});
