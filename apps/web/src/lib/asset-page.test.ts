import { describe, expect, it } from "vitest";

import type { Sale } from "./api";
import { neighbours, readAssetCode, soldSummary } from "./asset-page";

describe("readAssetCode", () => {
  it("normaliza o código", () => {
    expect(readAssetCode(" itsa4 ")).toBe("ITSA4");
    expect(readAssetCode("BRK.B")).toBe("BRK.B");
  });

  it("recusa vazio, longo ou com caracteres estranhos", () => {
    expect(readAssetCode(null)).toBeNull();
    expect(readAssetCode("")).toBeNull();
    expect(readAssetCode("ABCDEFGHIJKLM")).toBeNull();
    expect(readAssetCode("PETR4/../x")).toBeNull();
    expect(readAssetCode("<b>")).toBeNull();
    expect(readAssetCode("..")).toBeNull();
    expect(readAssetCode("-X")).toBeNull();
  });
});

describe("navegação entre ativos", () => {
  it("anda em ordem alfabética, sem dar a volta", () => {
    const tickers = ["WEGE3", "ITSA4", "BBAS3"];
    expect(neighbours(tickers, "ITSA4")).toEqual({ previous: "BBAS3", next: "WEGE3" });
    expect(neighbours(tickers, "BBAS3")).toEqual({ previous: null, next: "ITSA4" });
    expect(neighbours(tickers, "WEGE3")).toEqual({ previous: "ITSA4", next: null });
  });

  it("ativo fora das posições não tem vizinhos", () => {
    expect(neighbours(["ITSA4"], "PETR4")).toEqual({ previous: null, next: null });
  });
});

describe("resumo do ativo vendido", () => {
  const sale: Sale = {
    trade_date: "2025-03-10",
    ticker: "PETR4",
    quantity: "100",
    proceeds: "3000.00",
    cost_basis: "2500.00",
    profit: "500.00",
    currency: "BRL",
    cost_pending: false,
  };

  it("soma lucro e prejuízo e guarda a última venda", () => {
    const loss = { ...sale, trade_date: "2025-07-01", proceeds: "900.00", profit: "-120.50" };
    expect(soldSummary([loss, sale])).toEqual({
      profit: "379.50",
      proceeds: "3900.00",
      count: 2,
      last: "2025-07-01",
      currency: "BRL",
    });
  });

  it("sem vendas, nada", () => {
    expect(soldSummary([])).toBeNull();
  });
});
