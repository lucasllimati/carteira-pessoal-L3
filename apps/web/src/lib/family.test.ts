import { describe, expect, it } from "vitest";

import { classShares, positionRows, receivedMonths, shareCurrencies } from "./family";

const position = (
  ticker: string,
  currency: "BRL" | "USD",
  total_cost: string,
  market_value: string | null,
) => ({ ticker, currency, total_cost, market_value });

describe("positionRows", () => {
  it("usa o valor de mercado quando há, senão o custo, e ordena do maior para o menor", () => {
    const rows = positionRows(
      [
        position("AAAA3", "BRL", "100.00", null),
        position("BBBB3", "BRL", "50.00", "500.00"),
        position("VOO", "USD", "900.00", null),
      ],
      "BRL",
    );

    expect(rows.map((r) => [r.ticker, r.value, r.quoted])).toEqual([
      ["BBBB3", "500.00", true],
      ["AAAA3", "100.00", false],
    ]);
  });
});

describe("shareCurrencies", () => {
  it("junta as moedas das posições, dos investimentos por valor e dos proventos", () => {
    const found = shareCurrencies({
      positions: [{ currency: "USD" }],
      holdings: [{ currency: "BRL" }],
      income: [{ currency: "BRL" }],
    });

    expect(found).toEqual(["BRL", "USD"]);
  });

  it("sem nada, não há moeda", () => {
    expect(shareCurrencies({ positions: [], holdings: [], income: [] })).toEqual([]);
  });
});

describe("receivedMonths", () => {
  it("pega os últimos 12 meses até o atual, da moeda pedida", () => {
    const months = Array.from({ length: 14 }, (_, i) => ({
      month: `${i < 12 ? 2025 : 2026}-${String((i % 12) + 1).padStart(2, "0")}`,
      currency: "BRL" as const,
      amount: "1.00",
    }));

    const result = receivedMonths(months, "BRL", "2026-01");

    expect(result).toHaveLength(12);
    expect(result[0].month).toBe("2025-02");
    expect(result.at(-1)?.month).toBe("2026-01");
  });
});

describe("classShares", () => {
  it("soma o valor por classe e diz a fatia de cada uma, da maior à menor", () => {
    const rows = [
      { asset_class: "fiis", value: "100.00" },
      { asset_class: "acoes", value: "250.00" },
      { asset_class: "fiis", value: "50.00" },
    ];

    expect(classShares(rows)).toEqual([
      { assetClass: "acoes", value: "250.00", share: "62.5" },
      { assetClass: "fiis", value: "150.00", share: "37.5" },
    ]);
  });

  it("sem valor, não há fatia", () => {
    expect(classShares([])).toEqual([]);
  });
});
