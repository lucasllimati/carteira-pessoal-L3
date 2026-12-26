import { describe, expect, it } from "vitest";

import type { CompanyReport, FundReport, WatchItem } from "@/lib/api";

import { multiplesText, watchCodes } from "./watch-multiples";

const item = (ticker: string, market_price: string | null = "15", currency = "BRL") =>
  ({ ticker, market_price, currency }) as WatchItem;
const COMPANY: CompanyReport = {
  ticker: "ZZZZ3",
  reference: "2026-09-30",
  book_value: "10",
  profit: "2",
};
const FUND = { ticker: "YYYY11", reference: "2026-11-01", book_value: "12" } as FundReport;
const REPORTS = { companies: [COMPANY], funds: [FUND] };

it("pergunta só pelos da B3 que têm preço", () => {
  const items = [item("ZZZZ3"), item("YYYY11"), item("AAPL", "1", "USD"), item("XXXX4", null)];
  expect(watchCodes([...items, item("BTC-USD")])).toEqual(["YYYY11", "ZZZZ3"]);
});

describe("multiplesText", () => {
  it("ação, fundo e quem não tem balanço", () => {
    expect(multiplesText(item("ZZZZ3"), REPORTS)).toBe(
      "P/L 7,50 · P/VP 1,50 (balanço de 30/09/2026)",
    );
    expect(multiplesText(item("YYYY11"), REPORTS)).toBe("P/VP 1,25 (informe de novembro de 2026)");
    expect(multiplesText(item("XXXX3"), REPORTS)).toBeNull();
  });

  it("diz que há prejuízo no lugar do P/L, e não mostra o que não se compara", () => {
    const loss = { companies: [{ ...COMPANY, profit: "-1" }], funds: [] };
    expect(multiplesText(item("ZZZZ3"), loss)).toContain("prejuízo em 12 meses · P/VP 1,50");
    expect(multiplesText(item("ZZZZ3", "15000"), REPORTS)).toBeNull();
  });
});
