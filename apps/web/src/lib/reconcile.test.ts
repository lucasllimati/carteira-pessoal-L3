import { describe, expect, it } from "vitest";

import type { FinanceTransaction, Reconciliation } from "./api";
import type { FinanceCategory } from "./finance";
import {
  byCategory,
  hintsOf,
  leftOf,
  looseIncome,
  missingOf,
  monthMoney,
  nextPending,
  ownOf,
  transferPair,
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
  reference_on: null,
  paid_with: null,
  reminder: null,
  reminder_on: null,
  related: [],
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
      sums: [],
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

  it("no gasto dividido, diz a parte da pessoa e o que falta voltar", () => {
    const split = (reimbursed: string) => tx({ own_share: "500.00", reimbursed });
    expect([missingOf(split("0.00")), ownOf(split("0.00"))]).toEqual(["1000.00", "500.00"]);
    expect([missingOf(split("400.00")), ownOf(split("400.00"))]).toEqual(["600.00", "500.00"]);
    expect([missingOf(split("1100.00")), ownOf(split("1100.00"))]).toEqual(["0.00", "400.00"]);
    expect([missingOf(tx({})), ownOf(tx({}))]).toEqual(["0.00", "1500.00"]);
  });

  it("faz uma pergunta por lançamento: transferência, devolução e só então a categoria", () => {
    const sent = tx({ id: "sent", account_id: "a", amount: "-90.00" });
    const got = tx({ id: "got", account_id: "b", amount: "90.00" });
    const pix = tx({ id: "pix", account_id: "a", amount: "7.00" });
    const shop = tx({ id: "shop", account_id: "a", amount: "-3.00" });
    const done = tx({ id: "done", account_id: "a", amount: "-4.00" });
    const guess = (transaction_id: string) =>
      ({ transaction_id, name: "Compras" }) as Reconciliation["guesses"][number];
    const hints = hintsOf({
      totals: [],
      transactions: [sent, got, pix, shop, done],
      pending: ["sent", "got", "pix", "shop"],
      suggestions: [
        { income_id: "got", expense: shop, reason: "amount" },
        { income_id: "pix", expense: shop, reason: "habit" },
      ],
      sums: [],
      guesses: [guess("pix"), guess("shop"), guess("done")],
      reimbursements: [],
      receivable: [],
      other_months: [],
    });
    expect([...hints].map(([id, hint]) => [id, hint.kind])).toEqual([
      ["sent", "transfer"],
      ["got", "transfer"],
      ["pix", "refund"],
      ["shop", "category"],
    ]);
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

it("duas entradas que juntas fecham um gasto: cada uma aponta a outra", () => {
  const dinner = tx({ id: "jantar", amount: "-100.00" });
  const ana = tx({ id: "ana", amount: "37.00" });
  const bia = tx({ id: "bia", amount: "63.00" });
  const hints = hintsOf({
    transactions: [dinner, ana, bia],
    pending: ["ana", "bia"],
    suggestions: [],
    sums: [{ expense: dinner, income_ids: ["ana", "bia"] }],
    guesses: [{ transaction_id: "ana", name: "Salário" }],
  } as unknown as Reconciliation);
  const others = (id: string) => {
    const hint = hints.get(id);
    return hint?.kind === "sum" ? hint.others.map((o) => o.id) : null;
  };
  expect([others("ana"), others("bia")]).toEqual([["bia"], ["ana"]]);
});
