import { describe, expect, it } from "vitest";

import type { FinanceTransaction, Reconciliation } from "./api";
import type { FinanceCategory } from "./finance";
import { expensesFor, leftOf, monthMoney } from "./reconcile";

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
      loose: [tx({ amount: "200.00" }), tx({ amount: "50.00", category_id: "ree" })],
      expenses: [],
      reimbursements: [],
    };

    const [brl] = monthMoney(data, categories);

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

    expect(expensesFor(pix, all, "").map((t) => t.id)).toEqual(["perto", "depois", "antigo"]);
    expect(expensesFor(pix, all, "sao joao").map((t) => t.id)).toEqual(["antigo"]);
    expect(expensesFor(pix, all, "37,9").map((t) => t.id)).toEqual(["depois"]);
  });
});
