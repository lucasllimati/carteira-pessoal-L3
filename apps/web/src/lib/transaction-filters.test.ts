import { describe, expect, it } from "vitest";

import type { FinanceTransaction } from "./api";
import {
  countMore,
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
  reference_on: null,
  paid_with: null,
  reminder: null,
  reminder_on: null,
  related: [],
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

  it("separa por banco, fonte e subcategoria, também a de uma parte", () => {
    const part = { category_id: "x", subcategory_id: "s2", amount: "1.00" };
    const one = item({ origin: "bank", subcategory_id: "s1", parts: [part] });
    const ok = (filters: object) => matches(one, { ...NO_FILTERS, ...filters }, { bank: "rico" });
    expect([ok({ bank: "rico" }), ok({ bank: "nubank" })]).toEqual([true, false]);
    expect([ok({ source: "bank" }), ok({ source: "manual" })]).toEqual([true, false]);
    expect([ok({ subcategory: "s2" }), ok({ subcategory: "s3" })]).toEqual([true, false]);
    expect(hasFilter({ ...NO_FILTERS, bank: "rico" })).toBe(true);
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
      {
        posted_on,
        description: "x",
        tags: [],
        related: [],
        amount: "-1.00",
      } as unknown as FinanceTransaction,
      one,
    );
  expect([on("2026-12-05"), on("2026-12-06"), hasFilter(one)]).toEqual([true, false, true]);
  expect(withSaved([], { name: "a", filters: one })[0].filters.day).toBeUndefined();
});

describe("mais filtros", () => {
  const more = (part: Partial<typeof NO_FILTERS>) => ({ ...NO_FILTERS, ...part });

  it("faixa de valor olha o tamanho, sem o sinal, e ignora o que não dá para ler", () => {
    const at = (filters: Partial<typeof NO_FILTERS>) => matches(item({}), more(filters)); // -10,00
    expect([at({ min: "10" }), at({ min: "10,01" })]).toEqual([true, false]);
    expect([at({ max: "10,00" }), at({ max: "9,99" })]).toEqual([true, false]);
    expect(at({ min: "abc" })).toBe(true);
  });

  it("pessoa, vínculo, parcelas e terceiros", () => {
    const bia = more({ person: "Bia" });
    expect(matches(item({}), bia, { people: ["Bia"] })).toBe(true);
    expect(matches(item({}), bia)).toBe(false);
    expect(matches(item({}), more({ link: "with" }), { linked: true })).toBe(true);
    expect(matches(item({}), more({ link: "without" }), { linked: true })).toBe(false);
    expect(matches(item({}), more({ installments: true }))).toBe(false);
    expect(matches(item({ own_share: "5.00" }), more({ others: true }))).toBe(true);
  });

  it("contam como filtro, e o guardado com formato errado é descartado", () => {
    const used = more({ person: "Bia", others: true });
    expect([countMore(used), hasFilter(used)]).toEqual([2, true]);
    expect(readSaved(JSON.stringify([{ name: "a", filters: used }]))).toHaveLength(1);
    const wrong = [{ name: "a", filters: { ...used, min: 5 } }];
    expect(readSaved(JSON.stringify(wrong))).toEqual([]);
  });
});
