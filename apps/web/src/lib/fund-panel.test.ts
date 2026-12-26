import { describe, expect, it } from "vitest";

import type { FundReport, Position } from "./api";
import { fundRows, sortFunds } from "./fund-panel";

const position = (ticker: string, more: Partial<Position> = {}) =>
  ({
    ticker,
    asset_class: "fiis",
    currency: "BRL",
    market_price: "10.00",
    market_value: "100.00",
    total_cost: "90.00",
    recurring_per_share: "1.20",
    ...more,
  }) as Position;
const report = (ticker: string, doubtful = false): FundReport => ({
  ticker,
  reference: "2026-11-01",
  book_value: "8.00",
  net_worth: null,
  holders: 10,
  vacancy: { reference: "2026-09-30", percent: "91.00", buildings: 2, doubtful },
  vacancy_before: null,
});

describe("fundRows", () => {
  it("junta a posição, o informe e a conta do rendimento, só dos FIIs", () => {
    const [row, ...rest] = fundRows(
      [position("AAAA11"), position("ITSA4", { asset_class: "acoes" })],
      [report("AAAA11")],
      [],
    );
    expect(rest).toEqual([]);
    expect(row.ratio).toBe(1.25);
    expect(row.yieldPct).toBeCloseTo(12);
    expect(row.vacancy).toBe(91);
  });

  it("não afirma a vacância duvidosa nem inventa sem preço ou sem informe", () => {
    const [doubt, bare] = fundRows(
      [position("AAAA11"), position("BBBB11", { market_price: null })],
      [report("AAAA11", true)],
      [],
    );
    expect(doubt.vacancy).toBeNull();
    expect([bare.report, bare.ratio, bare.yieldPct]).toEqual([null, null, null]);
  });
});

describe("sortFunds", () => {
  it("ordena pela coluna e deixa quem não tem o número no fim", () => {
    const rows = fundRows(
      [
        position("BBBB11", { recurring_per_share: null }),
        position("CCCC11", { recurring_per_share: "0.50" }),
        position("AAAA11"),
      ],
      [],
      [],
    );
    const order = (key: "yield" | "ticker" | "value", down: boolean) =>
      sortFunds(rows, key, down).map((r) => r.position.ticker[0]);
    expect(order("yield", true)).toEqual(["A", "C", "B"]);
    expect(order("yield", false)).toEqual(["C", "A", "B"]);
    expect(order("ticker", false)).toEqual(["A", "B", "C"]);
    expect(order("value", true)).toEqual(["A", "B", "C"]); // empate: pelo código
  });
});
