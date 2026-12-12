import { describe, expect, it } from "vitest";

import type { PortfolioIssue } from "./api";
import { describeIssue, sortIssues } from "./issues";

const base: PortfolioIssue = {
  kind: "cost_pending",
  ticker: "ITSA4",
  other: null,
  trade_id: null,
  trade_date: null,
  price: null,
  currency: null,
  close: null,
  deviation: null,
};

describe("describeIssue", () => {
  it("diz qual código virou qual", () => {
    const text = describeIssue({ ...base, kind: "ticker_change", ticker: "ISAE4", other: "TRPL4" });
    expect(text.title).toBe("Parece que TRPL4 virou ISAE4");
    expect(text.detail).toContain("preço médio de TRPL4 para ISAE4");
  });

  it("mostra o preço lançado, a diferença e o fechamento do dia", () => {
    const text = describeIssue({
      ...base,
      kind: "price_outlier",
      trade_id: "t1",
      trade_date: "2026-02-12",
      price: "100",
      currency: "BRL",
      close: "10.00",
      deviation: "900.00",
    });
    expect(text.detail.replace(/ /g, " ")).toBe(
      "Em 12/02/2026, R$ 100,00 por ação, 900,00% acima do fechamento do dia (R$ 10,00).",
    );
  });

  it("preço abaixo do fechamento diz abaixo, sem sinal", () => {
    const text = describeIssue({
      ...base,
      kind: "price_outlier",
      trade_date: "2026-02-12",
      price: "1",
      currency: "BRL",
      close: "10.00",
      deviation: "-90.00",
    });
    expect(text.detail).toContain("90,00% abaixo");
  });
});

describe("describeIssue com valores ocultos", () => {
  it("esconde o preço lançado e o fechamento, mas não a diferença", () => {
    const text = describeIssue(
      {
        ...base,
        kind: "price_outlier",
        trade_date: "2026-02-12",
        price: "100",
        currency: "BRL",
        close: "10.00",
        deviation: "900.00",
      },
      true,
    );
    expect(text.detail).toBe(
      "Em 12/02/2026, •••• por ação, 900,00% acima do fechamento do dia (••••).",
    );
  });
});

describe("sortIssues", () => {
  it("troca de código e custo antes do preço fora da curva", () => {
    const sorted = sortIssues([
      { ...base, kind: "price_outlier", ticker: "AAAA3" },
      { ...base, kind: "zero_cost", ticker: "BBBB3" },
      { ...base, kind: "ticker_change", ticker: "CCCC3" },
    ]);
    expect(sorted.map((i) => i.kind)).toEqual(["ticker_change", "zero_cost", "price_outlier"]);
  });
});
