import { describe, expect, it } from "vitest";

import type { FinanceTransaction, Reconciliation } from "./api";
import type { FinanceCategory } from "./finance";
import {
  byCategory,
  filterTransactions,
  leftOf,
  looseIncome,
  missingOf,
  monthMoney,
  otherSides,
  ownOf,
  suggestExpense,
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
      expenses: [],
      incomes: [],
      reimbursements: [],
      receivable: [],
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

  it("oferece primeiro o gasto pago pouco antes da entrada", () => {
    const pix = tx({ id: "pix", amount: "500.00", posted_on: "2026-11-12" });
    const near = tx({ id: "perto" });
    const old = tx({ id: "antigo", posted_on: "2026-10-01", description: "Padaria São João" });
    const after = tx({ id: "depois", posted_on: "2026-11-13", amount: "-37.90" });
    const usd = tx({ id: "dolar", currency: "USD" });
    const all = [old, after, usd, near];

    expect(otherSides(pix, all, "").map((t) => t.id)).toEqual(["perto", "depois", "antigo"]);
    expect(otherSides(pix, all, "sao joao").map((t) => t.id)).toEqual(["antigo"]);
    expect(otherSides(pix, all, "37,9").map((t) => t.id)).toEqual(["depois"]);
  });

  it("para um gasto, oferece primeiro a entrada que veio logo depois", () => {
    const pix = (id: string, posted_on: string) => tx({ id, posted_on, amount: "10.00" });
    const found = otherSides(tx({}), [pix("antes", "2026-11-09"), pix("depois", "2026-11-12")], "");
    expect(found.map((t) => t.id)).toEqual(["depois", "antes"]);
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
    expect(what({ amount: "5.00", reimbursed: "5.00" })).toBe("Reembolso");
    expect(what({ reimbursed: "1500.00" })).toBe("Reembolsado por inteiro");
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

  it("sugere o gasto que combina com a entrada, e só ele", () => {
    const pix = (amount: string) => tx({ id: "pix", amount, posted_on: "2026-11-12" });
    const market = tx({ id: "mercado" });
    const split = tx({ id: "dividido", posted_on: "2026-09-01", own_share: "500.00" });
    const dinner = tx({ id: "jantar", amount: "-100.00", posted_on: "2026-11-11" });
    const pick = (amount: string, items = [market, dinner]) =>
      suggestExpense(pix(amount), items)?.id ?? null;
    expect(pick("500.00")).toBe("mercado"); // um terço
    expect(pick("33.33")).toBe("jantar"); // com um centavo de folga
    expect(pick("500.00", [market, split])).toBe("dividido"); // metade do que falta
    expect(pick("480.00")).toBeNull();
    // Gasto velho sem divisão e gasto depois da entrada não são sugeridos.
    expect(pick("500.00", [{ ...market, posted_on: "2026-10-01" }])).toBeNull();
    expect(pick("500.00", [{ ...market, posted_on: "2026-11-13" }])).toBeNull();
    expect(suggestExpense(market, [dinner])).toBeNull();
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
