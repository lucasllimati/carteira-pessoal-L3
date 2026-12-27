import { describe, expect, it } from "vitest";

import type { FinanceTransaction } from "./api";
import {
  hasFilter,
  matches,
  NO_FILTERS,
  readSaved,
  type SavedFilter,
  totals,
  transactionsCsv,
  withSaved,
} from "./transaction-filters";

const item = (part: Partial<FinanceTransaction>): FinanceTransaction => ({
  id: "1",
  account_id: "a",
  posted_on: "2026-03-10",
  amount: "-10.00",
  currency: "BRL",
  description: "Farmácia",
  note: null,
  category_id: "c",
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
  ...part,
});
const saved = (name: string, q = ""): SavedFilter => ({ name, filters: { ...NO_FILTERS, q } });

describe("filtros dos lançamentos", () => {
  it("acha sem acento, na descrição e na etiqueta", () => {
    expect(matches(item({}), { ...NO_FILTERS, q: "farmacia" })).toBe(true);
    expect(matches(item({ tags: ["Ana"] }), { ...NO_FILTERS, q: "ana" })).toBe(true);
    expect(matches(item({ reconciled: true }), { ...NO_FILTERS, pending: true })).toBe(false);
  });

  it("acha pelo valor e separa entradas de saídas", () => {
    const big = item({ amount: "-1500.00" });
    expect(matches(big, { ...NO_FILTERS, q: "1.500,00" })).toBe(true);
    expect(matches(big, { ...NO_FILTERS, q: "1501" })).toBe(false);
    expect(matches(big, { ...NO_FILTERS, way: "out" })).toBe(true);
    expect(matches(big, { ...NO_FILTERS, way: "in" })).toBe(false);
  });

  it("guarda pelo nome, e o mesmo nome troca", () => {
    const list = withSaved(withSaved([saved("Saúde")], saved("Casa")), saved("Saúde", "x"));

    expect(list.map((entry) => entry.name)).toEqual(["Casa", "Saúde"]);
    expect(list[1].filters.q).toBe("x");
    expect(readSaved(JSON.stringify(list))).toEqual(list);
  });

  it("ignora o que não tem o formato certo", () => {
    for (const bad of [null, "x", "{}", '[{"name":1}]', '[{"name":"a","filters":{"q":1}}]']) {
      expect(readSaved(bad)).toEqual([]);
    }
  });

  it("soma por moeda, sem as transferências", () => {
    expect(
      totals([
        item({}),
        item({ amount: "-5.50" }),
        item({ amount: "3.00" }),
        item({ amount: "-900.00", transfer_id: "t" }),
        item({ amount: "-1.00", currency: "USD" }),
      ]),
    ).toEqual([
      { currency: "BRL", out: "15.50", in: "3.00" },
      { currency: "USD", out: "1.00", in: "0.00" },
    ]);
  });

  it("o CSV abre no Excel e não executa fórmula", () => {
    const csv = transactionsCsv([item({ description: '=1+1;"x"', note: "@a", tags: ["b", "c"] })], {
      account: () => "Conta",
      category: () => "Saúde",
    });

    expect(csv.startsWith("\ufeffData;Descrição")).toBe(true);
    expect(csv).toContain(`10/03/2026;"'=1+1;""x""";Saúde;Conta;-10,00;BRL;b, c;'@a;;`);
  });
});

it("o dia vindo do calendário filtra, conta como filtro e não fica guardado", () => {
  const one = { ...NO_FILTERS, day: "2026-12-05" };
  const on = (posted_on: string) =>
    matches(
      { posted_on, description: "x", tags: [], amount: "-1.00" } as unknown as FinanceTransaction,
      one,
    );
  expect([on("2026-12-05"), on("2026-12-06"), hasFilter(one)]).toEqual([true, false, true]);
  expect(withSaved([], { name: "a", filters: one })[0].filters.day).toBeUndefined();
});
