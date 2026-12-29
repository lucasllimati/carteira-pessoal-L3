import { describe, expect, it } from "vitest";

import type { FinanceTransaction, FundingFlow } from "./api";
import { choicesFor, incomeCards, incomeGroups, totalsOf } from "./by-income";

const entry = (id: string, description: string, account_id = "bank") =>
  ({ id, description, account_id, title: null, posted_on: "2026-12-05" }) as FinanceTransaction;
const flow = (source_id: string | null, target_id: string | null, more: Partial<FundingFlow>) =>
  ({
    source: source_id ? "income" : "before",
    source_id,
    source_category_id: null,
    target: "expense",
    target_id,
    target_category_id: null,
    amount: "10.00",
    chosen: false,
    ...more,
  }) as FundingFlow;

const names = {
  cards: new Map([["visa", "Visa"]]),
  categories: new Map([
    ["food", "Mercado"],
    ["home", "Moradia"],
    ["invest", "Investimentos"],
  ]),
};
const transactions = [
  entry("s", "Salário"),
  entry("p", "Lucros"),
  entry("w", "Resgate"),
  entry("shop", "Loja", "visa"),
  entry("gas", "Posto", "visa"),
  entry("rent", "Aluguel"),
  entry("hair", "Cabeleireiro"),
  entry("cdb", "Aplicação"),
];
const flows = [
  flow("s", "rent", { target_category_id: "home", amount: "800.00", chosen: true }),
  flow("w", "hair", { source: "taken", amount: "40.00", chosen: true }),
  flow("s", "shop", { target_category_id: "food", amount: "30.00" }),
  flow("s", "shop", { target_category_id: "home", amount: "5.00" }),
  flow("s", "gas", { amount: "50.00" }),
  flow("p", "gas", { amount: "20.00" }),
  flow("p", "cdb", { target: "stored", target_category_id: "invest", amount: "300.00" }),
  flow("p", null, { target: "left", amount: "1.00" }),
];

describe("conciliar por renda", () => {
  const cards = incomeCards({ flows, transactions }, names);
  const card = (key: string) => cards.find((c) => c.key === key)!;

  it("junta por cartão, por categoria e pelo que foi guardado, do maior para o menor", () => {
    expect(card("s").groups.map((g) => [g.label, g.amount, g.items.length])).toEqual([
      ["Moradia", "800.00", 1],
      ["Cartão Visa", "85.00", 2],
    ]);
    expect(card("p").groups.map((g) => g.label)).toEqual([
      "Guardado: Investimentos",
      "Cartão Visa",
    ]);
  });

  it("a compra em duas categorias é uma linha, e o gasto de duas rendas avisa", () => {
    const visa = card("s").groups[1].items;
    expect(visa.map((i) => [i.name, i.amount, i.part])).toEqual([
      ["Posto", "50.00", true],
      ["Loja", "35.00", false],
    ]);
  });

  it("confirma só o que está pela ordem, e o dividido só na primeira renda", () => {
    expect(card("s").open).toEqual(["shop", "gas"]);
    expect(card("s").done).toBe(false);
    expect(card("p").open).toEqual(["cdb"]); // o que foi guardado também se confere
    expect(card("p").done).toBe(false);
  });

  it("os resgates vêm primeiro, depois a renda maior, e a ordem não depende do que foi conferido", () => {
    expect(cards.map((c) => c.key)).toEqual(["w", "s", "p"]);
  });

  it("o resgate mostra o que pagou e já está conferido", () => {
    expect(card("w")).toMatchObject({ kind: "taken", total: "40.00", open: [], done: true });
    expect(card("w").groups[0].items[0].name).toBe("Cabeleireiro");
  });

  it("junta os resgates e as rendas da mesma categoria, com as somas", () => {
    const labels = new Map([["pay", "Trabalho"]]);
    const all = [
      { ...card("w"), key: "w2" },
      ...cards.map((c) => (c.kind === "income" ? { ...c, category: "pay" } : c)),
    ];
    const groups = incomeGroups(all, labels);
    expect(groups.map((g) => [g.label, g.cards.length, g.total])).toEqual([
      ["Resgates", 2, "80.00"],
      ["Trabalho", 2, "1206.00"],
    ]);
    expect(incomeGroups([card("s")], labels)[0].label).toBe("Entradas sem categoria");
    expect(totalsOf(cards)).toEqual({
      total: "1246.00",
      spent: "945.00",
      stored: "300.00",
      left: "1.00",
    });
  });

  it("separa o que já estava na conta da entrada do mês anterior", () => {
    const kinds = incomeCards(
      {
        transactions,
        flows: [flow(null, "rent", {}), flow("s", "hair", { source: "before", chosen: true })],
      },
      names,
    ).map((c) => c.kind);
    expect(kinds.sort()).toEqual(["earlier", "had"]);
  });
});

describe("escolher os gastos de uma renda", () => {
  it("soma o gasto inteiro, diz de onde sai hoje também do que saiu de um resgate", () => {
    const rows = choicesFor({ flows, transactions }, "s");
    expect(rows.map((r) => [r.id, r.amount, r.mine])).toEqual([
      ["rent", "800.00", true],
      ["cdb", "300.00", false],
      ["gas", "70.00", false],
      ["hair", "40.00", false],
      ["shop", "35.00", false],
    ]);
    expect(rows[2].from).toBe("Salário e Lucros");
  });

  it("do mês seguinte, só o que já é desta renda", () => {
    const next = [flow("s", "rent", { target: "left", chosen: true })];
    expect(choicesFor({ flows: next, transactions }, "s")).toHaveLength(1);
    expect(choicesFor({ flows: next, transactions }, "p")).toHaveLength(0);
  });
});
