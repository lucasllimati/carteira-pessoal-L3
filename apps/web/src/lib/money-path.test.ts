import { describe, expect, it } from "vitest";

import type { FundingFlow } from "./api";
import { moneyPath, pathLayout } from "./money-path";

const flow = (
  source: FundingFlow["source"],
  from: string | null,
  target: FundingFlow["target"],
  to: string | null,
  amount: string,
): FundingFlow => ({
  source,
  source_id: null,
  source_category_id: from,
  target,
  target_id: null,
  target_category_id: to,
  amount,
  chosen: false,
});
const names = new Map([
  ["s", "Salário"],
  ["l", "Lucros"],
  ["c", "Caixinha"],
  ["m", "Mercado"],
]);
const told = (nodes: { label: string; total: string }[]) => nodes.map((n) => [n.label, n.total]);

describe("caminho do dinheiro", () => {
  it("liga cada entrada ao que ela pagou, e os dois lados somam o mesmo", () => {
    const path = moneyPath(
      [
        flow("income", "s", "expense", "m", "300.10"),
        flow("income", "l", "expense", "m", "50.00"),
        flow("income", "l", "left", null, "20.00"),
        flow("income", "l", "stored", "c", "500.00"),
        flow("before", null, "expense", null, "9.90"),
      ],
      names,
    );
    expect(told(path?.from ?? [])).toEqual([
      ["Salário", "300.10"],
      ["Lucros", "570.00"],
      ["O que você já tinha", "9.90"],
    ]);
    expect(told(path?.to ?? [])).toEqual([
      ["Mercado", "350.10"],
      ["Sem categoria", "9.90"],
      ["Caixinha", "500.00"],
      ["Ficou na conta", "20.00"],
    ]);
    expect(path?.total).toBe("880.00");
    expect(path?.links).toContainEqual({ from: 1, to: 0, total: "50.00" });
  });

  it("junta os pequenos numa linha só, que não abre lançamentos", () => {
    const path = moneyPath(
      Array.from({ length: 10 }, (_, i) => flow("income", "s", "expense", `c${i}`, `${10 - i}.00`)),
      names,
    );
    expect(path?.to).toHaveLength(7);
    expect(told(path?.to ?? []).at(-1)).toEqual(["Outras 4", "10.00"]);
    expect(path?.to.at(-1)?.category).toBeUndefined();
    expect(path?.links.at(-1)).toEqual({ from: 0, to: 6, total: "10.00" });
  });

  it("precisa dos dois lados", () => {
    expect(moneyPath([], names)).toBeNull();
    expect(moneyPath([flow("before", null, "expense", "m", "1.00")], names)).toBeNull();
    expect(moneyPath([flow("income", "s", "left", null, "1.00")], names)).toBeNull();
  });

  it("os textos nunca se encostam e as faixas cabem nos nós", () => {
    const path = moneyPath(
      [
        flow("income", "s", "expense", "a", "9000.00"),
        flow("income", "s", "expense", "b", "1.00"),
        flow("income", "l", "expense", "a", "500.00"),
      ],
      names,
    );
    if (!path) throw new Error("sem caminho");
    const { height, to, ribbons } = pathLayout(path);
    for (let i = 1; i < to.length; i += 1)
      expect(to[i].center - to[i - 1].center).toBeGreaterThanOrEqual(40);
    expect(height).toBeGreaterThanOrEqual((to.at(-1)?.center ?? 0) + 20);
    const last = ribbons.filter((r) => r.to === 0).at(-1);
    expect((last?.end ?? 0) + (last?.size ?? 0)).toBeCloseTo(to[0].top + to[0].size);
  });
});
