import { describe, expect, it } from "vitest";

import type { AssetHistoryRow } from "./api";
import { fixLink, historyKindText, historySourceText, incomeMismatch } from "./asset-history";

const row: AssetHistoryRow = {
  id: "r1",
  day: "2022-06-06",
  kind: "buy",
  source: "note",
  quantity: "50",
  held: "53",
  currency: "BRL",
  unit_price: "16.10",
  amount: "805.00",
  fees: "0.00",
  average: "16.13",
  result: null,
  cost_pending: false,
  income_kind: null,
  held_on: null,
};
const income: AssetHistoryRow = {
  ...row,
  kind: "income",
  source: "import",
  quantity: "58",
  held: "68",
  income_kind: "jcp",
  held_on: "2022-06-30",
};

describe("histórico do ativo", () => {
  it("nomeia o passo e a origem", () => {
    expect(historyKindText(row)).toBe("Compra");
    expect(historyKindText({ ...row, kind: "reverse_split" })).toBe("Grupamento");
    expect(historyKindText(income)).toBe("JCP");
    expect(historyKindText({ ...income, income_kind: "outro" })).toBe("Provento");
    expect(historySourceText(row)).toBe("nota de corretagem");
  });

  it("aponta o provento pago por outra quantidade", () => {
    expect(incomeMismatch(income)).toBe(true);
    expect(incomeMismatch({ ...income, held: "58.0" })).toBe(false);
    expect(incomeMismatch({ ...income, quantity: null })).toBe(false);
    expect(incomeMismatch(row)).toBe(false);
  });

  it("leva cada linha para onde se corrige", () => {
    expect(fixLink(row)).toBeNull();
    expect(fixLink({ ...row, kind: "bonus" })).toBe("/lancamentos#eventos");
    expect(fixLink(income)).toBe("/proventos");
  });
});
