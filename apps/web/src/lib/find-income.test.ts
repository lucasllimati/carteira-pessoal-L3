import { describe, expect, it } from "vitest";

import type { IncomeEventItem } from "./api";
import { findIncome } from "./find-income";

const event = (over: Partial<IncomeEventItem>): IncomeEventItem => ({
  id: over.ticker ?? "x",
  pay_date: "2026-03-02",
  ex_date: null,
  ticker: "ITSA4",
  kind: "dividendo",
  amount: "50.00",
  quantity: "100",
  currency: "BRL",
  source: "auto",
  gross_amount: null,
  per_share: null,
  per_unit: null,
  reimbursement: false,
  import_file_name: null,
  created_at: "2026-03-02T00:00:00Z",
  edited_at: null,
  ...over,
});
const find = (events: IncomeEventItem[], amount: string, day = "2026-03-02") =>
  findIncome(events, { day, amount, currency: "BRL" }).map((m) => [
    m.event.ticker,
    m.kind,
    m.days,
    m.shares,
  ]);

describe("findIncome", () => {
  it("acha pelo valor, com até um centavo de diferença, e põe o mesmo dia na frente", () => {
    const events = [
      event({ ticker: "VALE3", pay_date: "2026-03-04" }),
      event({}),
      event({ ticker: "PETR4", amount: "80.00" }),
    ];
    expect(find(events, "50.01")).toEqual([
      ["ITSA4", "net", 0, null],
      ["VALE3", "net", 2, null],
    ]);
  });

  it("reconhece o bruto do JCP e a parte alugada", () => {
    const jcp = event({ kind: "jcp", amount: "82.50", gross_amount: "100.00" });
    expect(find([jcp], "100.00")).toEqual([["ITSA4", "gross", 0, null]]);
    expect(find([event({})], "30.00")).toEqual([["ITSA4", "part", 0, 60]]);
  });

  it("não inventa parte quando a ação paga centavos, a não ser em lotes", () => {
    const small = event({ amount: "20.00", quantity: "1000" });
    expect(find([small], "11.34")).toEqual([]);
    expect(find([small], "12.00")).toEqual([["ITSA4", "part", 0, 600]]);
  });

  it("mostra o parecido por último e ignora outra data ou moeda", () => {
    const events = [
      event({ ticker: "BBAS3", amount: "51.00", quantity: null }),
      event({ ticker: "WEGE3", pay_date: "2026-03-20" }),
      event({ ticker: "VOO", currency: "USD" }),
      event({}),
    ];
    expect(find(events, "50.00")).toEqual([
      ["ITSA4", "net", 0, null],
      ["BBAS3", "close", 0, null],
    ]);
  });
});
