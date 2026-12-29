import { describe, expect, it } from "vitest";

import type { FinanceTransaction, FundingFlow } from "./api";
import { hasPath, withRefunds } from "./money-path";
import { choose, type Column, moneyTree, NO_CHOICE, type TreeData, treeLayout } from "./money-tree";

const flow = (
  source: FundingFlow["source"],
  from: string | null,
  target: FundingFlow["target"],
  to: string | null,
  amount: string,
  entry: string | null = null,
): FundingFlow => ({
  source,
  source_id: null,
  source_category_id: from,
  target,
  target_id: entry,
  target_category_id: to,
  amount,
  chosen: false,
});
const entry = (id: string, category_id: string, subcategory_id: string | null, parts = []) =>
  ({ id, category_id, subcategory_id, parts, description: `Loja ${id}`, title: null }) as never;
const data = (flows: FundingFlow[], transactions: FinanceTransaction[] = []): TreeData => ({
  flows,
  transactions,
  categories: new Map([
    ["s", "Salário"],
    ["l", "Lucros"],
    ["c", "Caixinha"],
    ["m", "Mercado"],
    ["z", "Lazer"],
  ]),
  subcategories: new Map([
    ["f", "Feira"],
    ["a", "Atacado"],
  ]),
});
const told = (column?: Column) => column?.nodes.map((n) => [n.label, n.total]);
const MONTH = data(
  [
    flow("income", "s", "expense", "m", "300.10", "1"),
    flow("income", "l", "expense", "m", "50.00", "2"),
    flow("income", "l", "expense", "m", "10.00", "3"),
    flow("income", "l", "expense", "z", "5.00", "4"),
    flow("income", "l", "left", null, "20.00"),
    flow("income", "l", "stored", "c", "500.00", "5"),
    flow("before", null, "expense", null, "9.90"),
  ],
  [
    entry("1", "m", "f"),
    entry("2", "m", "a"),
    entry("3", "z", null, [{ category_id: "m", subcategory_id: "f", amount: "10.00" }] as never),
    entry("4", "z", null),
    entry("5", "c", null),
  ],
);

describe("o caminho que se abre", () => {
  it("fechado, liga cada entrada ao que ela pagou, e os dois lados somam o mesmo", () => {
    const { columns, links } = moneyTree(MONTH, NO_CHOICE);
    expect(told(columns[0])).toEqual([
      ["Salário", "300.10"],
      ["Lucros", "585.00"],
      ["O que você já tinha", "9.90"],
    ]);
    expect(told(columns[1])).toEqual([
      ["Mercado", "360.10"],
      ["Sem categoria", "9.90"],
      ["Lazer", "5.00"],
      ["Caixinha", "500.00"],
      ["Ficou na conta", "20.00"],
    ]);
    expect(columns.map((c) => c.total)).toEqual(["895.00", "895.00"]);
    expect(links[0]).toContainEqual({ from: 1, to: 0, total: "60.00", on: true });
  });

  it("abrir uma entrada mostra só o que ela pagou", () => {
    const { columns } = moneyTree(MONTH, choose(NO_CHOICE, "from", "income-l"));
    expect(columns).toHaveLength(2);
    expect(columns[1].total).toBe("585.00");
    expect(told(columns[1])?.[0]).toEqual(["Mercado", "60.00"]);
  });

  it("abrir a categoria mostra as subcategorias, até a parte de um gasto dividido", () => {
    const open = choose(NO_CHOICE, "to", "expense-m");
    const { columns } = moneyTree(MONTH, open);
    expect(told(columns[2])).toEqual([
      ["Feira", "310.10"],
      ["Atacado", "50.00"],
    ]);
    const deeper = moneyTree(MONTH, choose(open, "sub", "f"));
    expect(deeper.columns[3].nodes.map((n) => n.total)).toEqual(["300.10", "10.00"]);
    expect(deeper.links[1].map((l) => l.on)).toEqual([true, false]);
  });

  it("sem subcategoria nenhuma, vai direto aos lançamentos; o que ficou não abre", () => {
    const lazer = moneyTree(MONTH, choose(NO_CHOICE, "to", "expense-z"));
    expect(lazer.columns.map((c) => c.level)).toEqual(["from", "to", "entry"]);
    expect(moneyTree(MONTH, choose(NO_CHOICE, "to", "left")).columns).toHaveLength(2);
  });

  it("tocar de novo fecha, e trocar de nível esquece o que vinha depois", () => {
    const open = choose(choose(choose(NO_CHOICE, "from", "a"), "to", "b"), "sub", "c");
    expect(open).toMatchObject({ from: "a", to: "b", sub: "c" });
    expect(choose(open, "to", "b")).toEqual({ from: "a", wide: [] });
    expect(choose(open, "from", "x")).toEqual({ from: "x", wide: [] });
  });

  it("junta os pequenos em Outras, que se abre no lugar", () => {
    const many = data(
      Array.from({ length: 10 }, (_, i) => flow("income", "s", "expense", `c${i}`, `${10 - i}.00`)),
    );
    const folded = moneyTree(many, NO_CHOICE).columns[1];
    expect(folded.nodes).toHaveLength(7);
    expect(told(folded)?.at(-1)).toEqual(["Outras 4", "10.00"]);
    expect(moneyTree(many, { wide: ["to"] }).columns[1].nodes).toHaveLength(10);
  });

  it("precisa dos dois lados", () => {
    expect(hasPath([])).toBe(false);
    expect(hasPath([flow("before", null, "expense", "m", "1.00")])).toBe(false);
    expect(hasPath([flow("income", "s", "left", null, "1.00")])).toBe(false);
    expect(hasPath(MONTH.flows)).toBe(true);
  });

  it("os textos nunca se encostam e as faixas fecham com a barra de cada lado", () => {
    const tree = moneyTree(MONTH, choose(NO_CHOICE, "to", "expense-m"));
    const { height, bands, ribbons } = treeLayout(tree);
    for (const column of bands) {
      for (let i = 1; i < column.length; i += 1)
        expect(column[i].center - column[i - 1].center).toBeGreaterThan(43.99);
      expect(height).toBeGreaterThan((column.at(-1)?.center ?? 0) + 21.99);
    }
    const sum = (sizes: number[]) => sizes.reduce((a, b) => a + b, 0);
    expect(sum(ribbons[1].map((r) => r.startSize))).toBeCloseTo(bands[1][0].size);
    expect(sum(ribbons[1].map((r) => r.endSize))).toBeCloseTo(sum(bands[2].map((b) => b.size)));
  });
});

it("o reembolso ligado entra como origem do gasto que ele pagou", () => {
  const flows = withRefunds({
    flows: [flow("income", "s", "expense", "m", "20.00", "1")],
    returned: [{ income_id: "pix", expense_id: "1", category_id: "m", amount: "79.90" }],
  });
  const { columns } = moneyTree(data(flows, [entry("1", "m", null)]), NO_CHOICE);
  expect(told(columns[0])).toEqual([
    ["Reembolsos", "79.90"],
    ["Salário", "20.00"],
  ]);
  expect(told(columns[1])).toEqual([["Mercado", "99.90"]]);
});
