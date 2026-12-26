import { describe, expect, it } from "vitest";

import type { CompanyReport, FundReport, WatchItem } from "./api";

import { belowBook, multiplesText, watchCodes } from "./watch-multiples";

const item = (ticker: string, market_price: string | null = "15", currency = "BRL") =>
  ({ ticker, market_price, currency, quote_as_of: null }) as WatchItem;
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

describe("belowBook", () => {
  const asks = (max: string | null, price: string, quoted = "2026-12-23T18:00:00Z") =>
    belowBook(
      { ...item("YYYY11", price), max_price_to_book: max, quote_as_of: quoted },
      REPORTS,
      "2026-12-25",
    );

  it("avisa no limite ou abaixo, pelo número que a tela mostra", () => {
    expect(asks("1.25", "15")).toBe(true);
    expect(asks("1.25", "15.04")).toBe(true); // 1,253 aparece como 1,25
    expect(asks("1.24", "15")).toBe(false);
  });

  it("sem limite, sem balanço ou com a cotação parada, não avisa", () => {
    expect(asks(null, "15")).toBe(false);
    expect(asks("2", "15", "2026-12-01T18:00:00Z")).toBe(false);
    expect(belowBook({ ...item("XXXX3"), max_price_to_book: "9" }, REPORTS, "2026-12-25")).toBe(
      false,
    );
  });
});
