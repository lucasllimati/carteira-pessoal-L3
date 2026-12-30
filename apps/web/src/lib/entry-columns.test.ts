import { describe, expect, it } from "vitest";

import type { FinanceTransaction } from "./api";
import {
  cellValue,
  COLUMNS,
  type Context,
  DEFAULT_TABLE,
  fieldsOf,
  linksById,
  markedSums,
  moveColumn,
  rangeOf,
  readTable,
  sharesOf,
  sortEntries,
  tableCsv,
} from "./entry-columns";
import { NO_PEOPLE } from "./transaction-details";

const tx = (part: Partial<FinanceTransaction>): FinanceTransaction => ({
  id: "1",
  account_id: "a",
  posted_on: "2026-12-03",
  amount: "-300.00",
  currency: "BRL",
  description: "Mercado",
  title: null,
  note: null,
  category_id: null,
  category_source: null,
  origin: "bank",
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
  ...part,
});
const market = tx({ id: "m", own_share: "200.00" });
const pix = tx({ id: "p", amount: "100.00", description: "Pix", reimbursed: "100.00" });
const shop = tx({ id: "s", amount: "-80.00", description: "Loja" });
const context: Context = {
  accounts: new Map([
    ["a", "Conta"],
    ["b", "Outra"],
  ]),
  categories: [],
  subcategories: [],
  people: { ...NO_PEOPLE, owes: new Map([["m", [{ who: "Bia", amount: "100.00" }]]]) },
  links: linksById([{ transaction_id: "p", kind: "refund", other: market, amount: "100.00" }]),
  boxed: new Set(),
};

describe("colunas da tabela", () => {
  it("separa a parte da pessoa da de terceiros, com o sinal do lançamento", () => {
    expect(sharesOf(market)).toEqual({ mine: "-200.00", others: "-100.00" });
    expect(sharesOf(pix)).toEqual({ mine: "0.00", others: "100.00" });
    expect(sharesOf(shop)).toEqual({ mine: "-80.00", others: "0.00" });
    // O combinado não muda quando uma parte já voltou.
    expect(sharesOf({ ...market, reimbursed: "40.00" })?.mine).toBe("-200.00");
    expect(sharesOf(tx({ transfer_id: "t" }))).toBeNull();
  });

  it("soma os marcados: o Pix não diminui a parte dos gastos", () => {
    expect(markedSums([market, pix, shop])).toEqual([
      { currency: "BRL", out: "380.00", in: "100.00", mine: "280.00", others: "100.00" },
    ]);
  });

  it("diz a que está ligado e quem deve", () => {
    expect(cellValue("link", pix, context)).toBe("Paga Mercado");
    expect(cellValue("person", market, context)).toBe("Bia");
    const sent = tx({ id: "t", transfer_id: "g" });
    const other = tx({ id: "u", transfer_id: "g", account_id: "b", amount: "300.00" });
    const links = linksById([{ transaction_id: "t", kind: "transfer", other, amount: "300.00" }]);
    expect(cellValue("link", sent, { ...context, links })).toBe("Foi para Outra");
  });

  it("toda coluna tem valor para qualquer lançamento", () => {
    for (const { id } of COLUMNS) expect(typeof cellValue(id, market, context)).toBe("string");
  });

  it("ordena dinheiro pelo valor e deixa o vazio no fim nos dois sentidos", () => {
    const ids = (down: boolean, id: "total" | "person") =>
      sortEntries([shop, market, pix], { id, down }, context).map((item) => item.id);
    expect(ids(false, "total")).toEqual(["m", "s", "p"]);
    expect(ids(true, "total")).toEqual(["p", "s", "m"]);
    expect(ids(false, "person")[0]).toBe("m");
    expect(ids(true, "person")[0]).toBe("m");
  });

  it("muda a ordem das colunas e marca o intervalo do Shift", () => {
    const columns = DEFAULT_TABLE.columns;
    expect(moveColumn(columns, "total", "date")[0].id).toBe("total");
    expect(
      moveColumn(columns, "date", "account")
        .map((c) => c.id)
        .slice(0, 3),
    ).toEqual(["name", "account", "date"]);
    expect(rangeOf(["a", "b", "c", "d"], "c", "a")).toEqual(["a", "b", "c"]);
    expect(rangeOf(["a", "b"], null, "b")).toEqual(["b"]);
  });

  it("lê a escolha guardada sem quebrar com texto mexido ou coluna nova", () => {
    expect(readTable(null)).toEqual(DEFAULT_TABLE);
    expect(readTable("{")).toEqual(DEFAULT_TABLE);
    const saved = readTable(
      JSON.stringify({
        table: true,
        columns: [
          { id: "tags", on: true },
          { id: "sumiu", on: true },
          { id: "name", on: false },
        ],
        sort: { id: "total", down: false },
      }),
    );
    expect(saved.columns.slice(0, 2)).toEqual([
      { id: "tags", on: true },
      { id: "name", on: true }, // a descrição nunca some
    ]);
    expect(saved.columns).toHaveLength(COLUMNS.length);
    expect([saved.table, saved.sort.id]).toEqual([true, "total"]);
  });

  it("o CSV leva só as colunas ligadas, sem fórmula", () => {
    const csv = tableCsv([tx({ description: "=SOMA(A1)" })], ["date", "name", "total"], context);
    expect(csv).toBe("\ufeffData;Descrição;Total\r\n03/12/2026;'=SOMA(A1);-300,00\r\n");
  });

  it("o desfazer manda de volta todos os campos que a tabela muda", () => {
    expect(Object.keys(fieldsOf(market)).sort()).toEqual([
      "category_id",
      "category_source",
      "id",
      "is_fixed",
      "paid_with",
      "reconciled",
      "subcategory_id",
      "tags",
      "title",
    ]);
  });
});
