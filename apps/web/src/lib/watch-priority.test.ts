import { describe, expect, it } from "vitest";

import { compareWatched, type WatchSort } from "./watch-priority";

const item = (ticker: string, priority: number | null, ceiling_gap_pct: string | null) => ({
  ticker,
  priority,
  ceiling_gap_pct,
});
const LIST = [
  item("AAAA3", null, "30.00"),
  item("BBBB3", 5, "-10.00"),
  item("CCCC3", 5, "2.00"),
  item("DDDD3", 2, null),
];
const order = (sort: WatchSort) =>
  [...LIST]
    .sort((a, b) => compareWatched(a, b, sort))
    .map((i) => i.ticker[0])
    .join("");

describe("compareWatched", () => {
  it("a maior nota vem primeiro; no empate, o mais perto do teto; sem nota, no fim", () => {
    expect(order("priority")).toBe("CBDA");
  });

  it("pelo teto, quem está mais abaixo dele primeiro; sem teto, no fim", () => {
    expect(order("ceiling")).toBe("ACBD");
  });

  it("por código", () => {
    expect(order("ticker")).toBe("ABCD");
  });
});
