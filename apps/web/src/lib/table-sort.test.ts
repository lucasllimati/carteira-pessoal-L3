import { describe, expect, it } from "vitest";

import { nextOrder, orderRows } from "./table-sort";

describe("nextOrder", () => {
  it("coluna nova começa do maior, ou em A–Z nos nomes; a mesma inverte", () => {
    expect(nextOrder({ key: "a", down: true }, "b")).toEqual({ key: "b", down: true });
    expect(nextOrder({ key: "a", down: true }, "b", true)).toEqual({ key: "b", down: false });
    expect(nextOrder({ key: "b", down: false }, "b", true)).toEqual({ key: "b", down: true });
  });
});

describe("orderRows", () => {
  it("quem não tem o dado fica no fim nas duas direções", () => {
    const rows = [null, 1, 10, 2];
    expect(orderRows(rows, (v) => v, true)).toEqual([10, 2, 1, null]);
    expect(orderRows(rows, (v) => v, false)).toEqual([1, 2, 10, null]);
  });
});
