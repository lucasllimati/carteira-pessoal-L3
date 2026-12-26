import { describe, expect, it } from "vitest";

import type { CompanyReport, CorporateEventItem, Position } from "./api";
import { changeAfter, multiplesOf, stockTickers } from "./company-report";

const REPORT: CompanyReport = {
  ticker: "ZZZZ3",
  reference: "2026-09-30",
  book_value: "10",
  profit: "2",
};
const event = (kind: string, event_date: string, ticker = "ZZZZ3") =>
  ({ kind, event_date, ticker }) as CorporateEventItem;

describe("multiplesOf", () => {
  it("divide o preço pelo lucro e pelo patrimônio", () => {
    expect(multiplesOf("15.00", REPORT)).toEqual({
      priceToEarnings: 7.5,
      priceToBook: 1.5,
      returnOnEquity: 20,
      note: null,
    });
  });

  it("não inventa P/L no prejuízo, nem P/VP com patrimônio negativo", () => {
    expect(multiplesOf("15", { ...REPORT, profit: "-2" })).toMatchObject({
      priceToEarnings: null,
      priceToBook: 1.5,
      returnOnEquity: -20,
    });
    expect(multiplesOf("15", { ...REPORT, book_value: "-10" })).toMatchObject({
      priceToEarnings: 7.5,
      priceToBook: null,
      returnOnEquity: null,
    });
    expect(multiplesOf("15", { ...REPORT, profit: null }).priceToEarnings).toBeNull();
  });

  it("sem cotação, com erro de unidade ou depois de um desdobramento, fica em branco", () => {
    for (const [price, change] of [
      [null, null],
      ["15000", null],
      ["0.01", null],
      ["15", "split"],
    ] as const) {
      const found = multiplesOf(price, REPORT, change);
      expect([found.priceToEarnings, found.priceToBook]).toEqual([null, null]);
      expect(found.note).not.toBeNull();
    }
  });

  it("a bonificação só avisa", () => {
    const found = multiplesOf("15", REPORT, "bonus");
    expect(found.priceToEarnings).toBe(7.5);
    expect(found.note).toContain("bonificação");
  });
});

it("changeAfter olha só os eventos do ativo depois do balanço", () => {
  expect(changeAfter([event("split", "2026-09-30")], REPORT)).toBeNull();
  expect(changeAfter([event("split", "2026-10-01", "YYYY3")], REPORT)).toBeNull();
  expect(changeAfter([event("bonus", "2026-12-01")], REPORT)).toBe("bonus");
  expect(
    changeAfter([event("bonus", "2026-12-01"), event("reverse_split", "2026-12-02")], REPORT),
  ).toBe("split");
});

it("stockTickers pede só as ações, em ordem", () => {
  const of = (ticker: string, asset_class: string) => ({ ticker, asset_class }) as Position;
  expect(stockTickers([of("YYYY4", "acoes"), of("ZZZZ11", "fiis"), of("AAAA3", "acoes")])).toEqual([
    "AAAA3",
    "YYYY4",
  ]);
});
