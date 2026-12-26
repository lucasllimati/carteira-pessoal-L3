import { describe, expect, it } from "vitest";

import type { CompanyReport, PortfolioReturns, Position } from "./api";
import { compareLines, comparePair, type CompareSide } from "./compare-assets";

const position = (ticker: string, over: Partial<Position> = {}): Position =>
  ({
    ticker,
    asset_class: "acoes",
    currency: "BRL",
    market_price: "10.00",
    market_value: "1000.00",
    total_cost: "800.00",
    average_cost: "8.00",
    weight_pct: "10.00",
    income_received: "50.00",
    total_return_pct: "31.25",
    recurring_per_share: "0.50",
    ...over,
  }) as Position;
const side = (over: Partial<CompareSide> = {}): CompareSide => ({
  position: position("ITSA4"),
  company: null,
  fund: null,
  returns: null,
  ...over,
});
const REPORT: CompanyReport = {
  ticker: "ITSA4",
  reference: "2026-09-30",
  book_value: "8",
  profit: "2",
};
const valuesOf = (sides: CompareSide[], label: string, hidden = false) =>
  compareLines(sides, [], hidden).find((l) => l.label === label)?.values;

describe("compareLines", () => {
  it("junta carteira, balanço e rentabilidade, e marca o que falta", () => {
    const returns = { totals: { portfolio: "12.50", cdi: "10.00" }, max_drawdown: "-8.00" };
    const sides = [side({ company: REPORT, returns: returns as PortfolioReturns }), side()];
    expect(valuesOf(sides, "P/L")).toEqual(["5,00", "—"]);
    expect(valuesOf(sides, "P/VP")).toEqual(["1,25", "—"]);
    expect(valuesOf(sides, "Rentabilidade em 12 meses")).toEqual(["+12,50%", "—"]);
    expect(valuesOf(sides, "Proventos em 12 meses")).toEqual(["5,00%", "5,00%"]);
  });
  it("some a linha que não vale para nenhum dos dois", () => {
    expect(valuesOf([side(), side()], "Área vazia (vacância)")).toBeUndefined();
  });
  it("com os valores ocultos, o que é da pessoa não aparece", () => {
    const text = JSON.stringify(compareLines([side(), side()], [], true));
    expect(text).not.toContain("1.000,00");
    expect(text).not.toContain("31,25");
  });
});

describe("comparePair", () => {
  const list = [
    position("ITSA4", { weight_pct: "10" }),
    position("HGLG11", { weight_pct: "30", asset_class: "fiis" }),
    position("MXRF11", { weight_pct: "5", asset_class: "fiis" }),
  ];
  const codes = (a: string | null, b: string | null) =>
    comparePair(list, a, b)?.map((p) => p.ticker);
  it("usa a URL e completa com o maior da mesma classe", () => {
    expect(codes("itsa4", "MXRF11")).toEqual(["ITSA4", "MXRF11"]);
    expect(codes(null, null)).toEqual(["HGLG11", "MXRF11"]);
    expect(codes("ITSA4", "ITSA4")).toEqual(["ITSA4", "HGLG11"]);
    expect(codes("NADA3", "HGLG11")).toEqual(["ITSA4", "HGLG11"]);
  });
  it("com um ativo só, não há par", () => {
    expect(comparePair(list.slice(0, 1), null, null)).toBeNull();
  });
});
