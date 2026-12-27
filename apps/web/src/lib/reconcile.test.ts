import { describe, expect, it } from "vitest";

import type { FinanceTransaction, Reconciliation } from "./api";
import type { FinanceCategory } from "./finance";
import {
  byCategory,
  filterTransactions,
  leftOf,
  linkMath,
  looseIncome,
  missingOf,
  monthMoney,
  nextPending,
  ownOf,
  transferPair,
  whatIs,
} from "./reconcile";

const tx = (over: Partial<FinanceTransaction>): FinanceTransaction => ({
  id: "t",
  account_id: "a",
  posted_on: "2026-11-10",
  amount: "-1500.00",
  currency: "BRL",
  description: "Supermercado",
  note: null,
  category_id: null,
  category_source: null,
  origin: "manual",
  import_id: null,
  transfer_id: null,
  tags: [],
  reconciled: false,
  reimbursed: "0.00",
  own_share: null,
  subcategory_id: null,
  is_fixed: null,
  parts: [],
  installment: null,
  invoice: null,
  title: null,
  ...over,
});
const category = (id: string, kind: "income" | "expense", name: string) =>
  ({ id, kind, name }) as FinanceCategory;
const categories = [
  category("sal", "income", "Salário"),
  category("luc", "income", "Lucros"),
  category("ree", "income", "Reembolsos"),
  category("mer", "expense", "Mercado"),
];

describe("conciliar", () => {
  it("diz o que sobra de cada lançamento", () => {
    expect(leftOf(tx({ reimbursed: "1000.00" }))).toBe("500.00");
    expect(leftOf(tx({ amount: "80.00" }))).toBe("80.00");
  });

  it("separa a renda com origem das entradas soltas", () => {
    const total = (category_id: string | null, kind: "income" | "expense", value: string) => ({
      category_id,
      kind,
      currency: "BRL" as const,
      total: value,
      count: 1,
    });
    const data: Reconciliation = {
      totals: [
        total("sal", "income", "1000.00"),
        total("luc", "income", "2000.00"),
        total("ree", "income", "50.00"),
        total(null, "income", "200.00"),
        total("mer", "expense", "500.00"),
      ],
      transactions: [
        tx({ id: "p", amount: "200.00" }),
        tx({ id: "r", amount: "50.00", category_id: "ree" }),
        tx({ id: "s", amount: "1000.00", category_id: "sal" }),
        tx({ id: "g", amount: "-9.00" }),
        tx({ id: "e", amount: "10.00", account_id: "cartao" }),
      ],
      pending: ["p", "r", "g", "e"],
      suggestions: [],
      guesses: [],
      reimbursements: [],
      receivable: [],
      other_months: [],
    };

    const [brl] = monthMoney(data, looseIncome(data, new Set(["cartao"])), categories);

    expect(brl.sources.map((s) => s.label)).toEqual(["Lucros", "Salário"]);
    expect([brl.income, brl.loose, brl.spent, brl.left]).toEqual([
      "3000.00",
      "250.00",
      "500.00",
      "2500.00",
    ]);
  });

  it("o troco de uma devolução já ligada conta como renda, e não como falta", () => {
    const data = {
      totals: [{ category_id: "ree", kind: "income", currency: "BRL", total: "0.10", count: 1 }],
      transactions: [tx({ id: "g", amount: "80.00", reimbursed: "79.90", category_id: "ree" })],
      pending: [],
    } as unknown as Reconciliation;
    const [brl] = monthMoney(data, [], categories);
    expect(brl.sources.map((s) => [s.label, s.total])).toEqual([["Troco de reembolsos", "0.10"]]);
    expect([brl.income, brl.loose]).toEqual(["0.10", "0.00"]);
  });

  it("reconhece o par de uma transferência entre contas", () => {
    const out = tx({ id: "sai", amount: "-300.00" });
    const pair = tx({ id: "entra", amount: "300.00", account_id: "b", posted_on: "2026-11-12" });
    expect(transferPair(out, [out, pair])?.id).toBe("entra");
    expect(transferPair(pair, [out, pair])?.id).toBe("sai");
    expect(transferPair(out, [{ ...pair, account_id: "a" }])).toBeNull();
    expect(transferPair(out, [{ ...pair, posted_on: "2026-11-14" }])).toBeNull();
    expect(transferPair(out, [{ ...pair, transfer_id: "t" }])).toBeNull();
  });

  it("diz o que cada transação é, ou que falta dizer", () => {
    const names = new Map(categories.map((c) => [c.id, c]));
    names.set("cx", { ...category("cx", "income", "Retirado da caixinha"), neutral: true });
    const what = (over: Partial<FinanceTransaction>) => whatIs(tx(over), new Set(["p"]), names);
    expect(what({ id: "p" })).toBeNull();
    expect(what({ category_id: "mer" })).toBe("Mercado");
    expect(what({ category_id: "cx", amount: "5.00" })).toContain("fora dos totais");
    expect(what({ amount: "5.00", reimbursed: "5.00" })).toBe("Devolução de um gasto");
    expect(what({ reimbursed: "1500.00" })).toBe("Devolvido por inteiro");
    expect(what({ own_share: "0.00" })).toBe("De outra pessoa");
    expect(what({ transfer_id: "t" })).toBe("Transferência entre contas");
  });

  it("filtra por situação, sentido, conta e busca", () => {
    const items = [
      tx({ id: "p" }),
      tx({ id: "in", amount: "80.00", account_id: "b" }),
      tx({ id: "x", description: "Padaria São João", amount: "-37.90" }),
    ];
    const ids = (over: object) =>
      filterTransactions(items, new Set(["p"]), {
        show: "all",
        account: "",
        search: "",
        ...over,
      }).map((t) => t.id);
    expect(ids({ show: "pending" })).toEqual(["p"]);
    expect(ids({ show: "in" })).toEqual(["in"]);
    expect(ids({ show: "out" })).toEqual(["p", "x"]);
    expect(ids({ account: "b" })).toEqual(["in"]);
    expect(ids({ search: "sao" })).toEqual(["x"]);
    expect(ids({ search: "37,9" })).toEqual(["x"]);
  });

  it("no gasto dividido, diz a parte da pessoa e o que falta voltar", () => {
    const split = (reimbursed: string) => tx({ own_share: "500.00", reimbursed });
    expect([missingOf(split("0.00")), ownOf(split("0.00"))]).toEqual(["1000.00", "500.00"]);
    expect([missingOf(split("400.00")), ownOf(split("400.00"))]).toEqual(["600.00", "500.00"]);
    expect([missingOf(split("1100.00")), ownOf(split("1100.00"))]).toEqual(["0.00", "400.00"]);
    expect([missingOf(tx({})), ownOf(tx({}))]).toEqual(["0.00", "1500.00"]);
  });

  it("diz quanto liga e o que sobra de cada lado", () => {
    const pix = tx({ amount: "80.00" });
    const bill = tx({ amount: "-79.90" });
    expect(linkMath(pix, bill)).toEqual({
      linked: "79.90",
      tooMuch: false,
      incomeLeft: "0.10",
      expenseLeft: "0.00",
    });
    expect(linkMath(pix, bill, "30.00").expenseLeft).toBe("49.90");
    expect(linkMath(pix, bill, "80.00").tooMuch).toBe(true);
    expect(linkMath(pix, bill, "0.00").tooMuch).toBe(true);
  });

  it("na fila, vai para a próxima que falta e respeita as puladas", () => {
    const items = [tx({ id: "1" }), tx({ id: "2" }), tx({ id: "3" })];
    const next = (skipped: string[]) =>
      nextPending(items, new Set(["1", "3"]), new Set(skipped))?.id ?? null;
    expect(next([])).toBe("1");
    expect(next(["1"])).toBe("3");
    expect(next(["1", "3"])).toBeNull();
  });

  it("separa pelas categorias, com as sem categoria primeiro e o total de cada uma", () => {
    const names = new Map(categories.map((c) => [c.id, c]));
    const groups = byCategory(
      [
        tx({ id: "1", category_id: "sal", amount: "100.00" }),
        tx({ id: "2", category_id: "mer", amount: "-30.00" }),
        tx({ id: "3" }),
        tx({ id: "4", category_id: "mer", amount: "-5.50" }),
        tx({ id: "5", category_id: "mer", amount: "-2.00", currency: "USD" }),
      ],
      names,
    );
    expect(groups.map((g) => [g.name, g.items.map((i) => i.id)])).toEqual([
      ["Sem categoria", ["3"]],
      ["Mercado", ["2", "4", "5"]],
      ["Salário", ["1"]],
    ]);
    expect(groups[1].totals).toEqual([
      { currency: "BRL", total: "-35.50" },
      { currency: "USD", total: "-2.00" },
    ]);
  });
});
