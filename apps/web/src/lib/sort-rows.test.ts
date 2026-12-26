import { expect, it } from "vitest";

import type { Position } from "./api";
import { sortRows } from "./sort-rows";

const row = (ticker: string, value: number | null) => ({
  position: { ticker } as Position,
  value,
});
const ROWS = [row("B", 1), row("C", null), row("A", 1), row("D", 9)];
const order = (rows: { position: Position }[]) => rows.map((r) => r.position.ticker).join("");

it("ordena pelo número, com o vazio no fim nos dois sentidos e o empate pelo código", () => {
  expect(order(sortRows(ROWS, (r) => r.value, true))).toBe("DABC");
  expect(order(sortRows(ROWS, (r) => r.value, false))).toBe("ABDC");
});

it("sem coluna de número, ordena pelo código", () => {
  expect(order(sortRows(ROWS, null, false))).toBe("ABCD");
  expect(order(sortRows(ROWS, null, true))).toBe("DCBA");
});
