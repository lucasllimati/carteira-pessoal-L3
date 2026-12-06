import { describe, expect, it } from "vitest";

import { lendingByTicker } from "./lending-summary";

const item = (ticker: string, settled_on: string, net: string, lender = true) => ({
  ticker,
  lender,
  settled_on,
  gross: net,
  net,
});

describe("lendingByTicker", () => {
  it("soma o líquido de cada ativo nos últimos 12 meses, do maior para o menor", () => {
    const rows = lendingByTicker(
      [
        item("AAAA3", "2026-10-01", "10.00"),
        item("AAAA3", "2026-03-01", "5.50"),
        item("BBBB4", "2026-05-01", "30.00"),
      ],
      "2026-12-06",
    );

    expect(rows.map((r) => [r.ticker, r.contracts, r.net])).toEqual([
      ["BBBB4", 1, "30.00"],
      ["AAAA3", 2, "15.50"],
    ]);
  });

  it("deixa de fora o que passou de 12 meses, o futuro e o que você pegou emprestado", () => {
    const rows = lendingByTicker(
      [
        item("AAAA3", "2025-12-05", "99.00"),
        item("AAAA3", "2026-12-07", "99.00"),
        item("AAAA3", "2026-06-01", "99.00", false),
      ],
      "2026-12-06",
    );

    expect(rows).toEqual([]);
  });
});
