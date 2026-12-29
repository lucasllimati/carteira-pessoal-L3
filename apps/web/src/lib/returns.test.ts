import { describe, expect, it } from "vitest";

import type { PortfolioReturns } from "./api";
import {
  addCompared,
  annualized,
  assetKey,
  formatPoints,
  gainSummary,
  indexPct,
  monthGrid,
  periodStart,
  shareOfCdi,
  yearComparisons,
} from "./returns";

describe("periodStart", () => {
  it("goes back one or five years, or keeps everything", () => {
    expect(periodStart("12m", "2026-12-01")).toBe("2025-12-01");
    expect(periodStart("5y", "2026-12-01")).toBe("2021-12-01");
    expect(periodStart("all", "2026-12-01")).toBeNull();
  });
  it("lands on the last day when the month is shorter", () => {
    expect(periodStart("12m", "2028-02-29")).toBe("2027-02-28");
  });
});

describe("indexPct", () => {
  it("turns a base-100 index into the signed change", () => {
    expect(indexPct("110.0000")).toBe("10.00");
    expect(indexPct("98.7650")).toBe("-1.24");
    expect(indexPct("100.0000")).toBe("0.00");
  });
});

describe("monthGrid", () => {
  it("puts each month in its year row, newest year first, with the year total", () => {
    const grid = monthGrid(
      [
        { month: "2025-11", portfolio: "1.50", cdi: "0.90", gain: "15.00", income: "0.00" },
        { month: "2026-01", portfolio: "-2.00", cdi: "1.00", gain: "-20.00", income: "0.00" },
      ],
      [
        { year: 2025, portfolio: "1.50", cdi: "0.90", gain: "15.00", income: "0.00" },
        { year: 2026, portfolio: "-2.00", cdi: "1.00", gain: "-20.00", income: "0.00" },
      ],
    );

    expect(grid.map((row) => row.year)).toEqual([2026, 2025]);
    expect(grid[0].months[0]).toEqual({ portfolio: "-2.00", cdi: "1.00" });
    expect(grid[0].months[1]).toBeNull();
    expect(grid[1].months[10]).toEqual({ portfolio: "1.50", cdi: "0.90" });
    expect(grid[1].total).toEqual({ portfolio: "1.50", cdi: "0.90" });
  });
});

describe("annualized", () => {
  it("turns the period return into a yearly rate (CAGR)", () => {
    // 21% in two years = 10% a year.
    expect(annualized("21.00", "2025-01-01", "2027-01-01")).toBe("10.00");
  });

  it("is null under a year, where annualizing would only exaggerate", () => {
    expect(annualized("5.00", "2026-01-01", "2026-12-30")).toBeNull();
  });

  it("is null without a number or after losing everything", () => {
    expect(annualized(null, "2020-01-01", "2026-01-01")).toBeNull();
    expect(annualized("-100.00", "2020-01-01", "2026-01-01")).toBeNull();
  });
});

describe("shareOfCdi", () => {
  it("says how much of the CDI the portfolio made", () => {
    expect(shareOfCdi("12.00", "10.00")).toBe("120");
    expect(shareOfCdi("0.00", "10.00")).toBe("0");
  });

  it('is null when the portfolio lost money: "-20% do CDI" says nothing (revisão 2026-12-14)', () => {
    expect(shareOfCdi("-2.00", "10.00")).toBeNull();
  });

  it("is null when the CDI is missing or not positive", () => {
    expect(shareOfCdi("12.00", null)).toBeNull();
    expect(shareOfCdi("12.00", "0.00")).toBeNull();
    expect(shareOfCdi(null, "10.00")).toBeNull();
  });
});

describe("gainSummary", () => {
  const data = {
    months: [
      { month: "2026-11", portfolio: "2.00", cdi: "0.90", gain: "200.00", income: "10.00" },
      { month: "2026-12", portfolio: "-1.00", cdi: "0.40", gain: "-110.00", income: "5.00" },
    ],
    years: [
      { year: 2025, portfolio: "5.00", cdi: "11.00", gain: "300.00", income: "20.00" },
      { year: 2026, portfolio: "8.00", cdi: "12.00", gain: "700.00", income: "60.00" },
    ],
    totals: { portfolio: "13.40", cdi: "24.30" },
    period_gain: { gain: "1000.00", income: "80.00" },
    points: [{ date: "2025-03-10" }],
  } as unknown as PortfolioReturns;

  it("junta o mês, o ano e desde o início, com o CDI ao lado", () => {
    expect(gainSummary(data, "2026-12-12")).toEqual({
      month: { gain: "-110.00", income: "5.00", pct: "-1.00", cdi: "0.40" },
      year: { gain: "700.00", income: "60.00", pct: "8.00", cdi: "12.00" },
      total: { gain: "1000.00", income: "80.00", pct: "13.40", cdi: "24.30", since: "2025-03-10" },
    });
  });

  it("mês ou ano sem ponto ainda fica vazio, não pega o anterior", () => {
    const summary = gainSummary(data, "2027-01-04");

    expect(summary?.month).toBeNull();
    expect(summary?.year).toBeNull();
    expect(summary?.total?.gain).toBe("1000.00");
  });

  it("sem série não há resumo", () => {
    expect(gainSummary({ ...data, period_gain: null, points: [] }, "2026-12-12")).toBeNull();
  });
});

describe("yearComparisons", () => {
  const year = (year: number, portfolio: string, rest = {}) => ({
    year,
    portfolio,
    cdi: null,
    gain: "0.00",
    income: "0.00",
    ...rest,
  });

  it("diz quantos pontos a carteira ficou acima ou abaixo de cada índice escolhido", () => {
    const rows = yearComparisons(
      [
        year(2025, "8.00", { cdi: "10.50", ibovespa: "-2.00", sp500: "5.00" }),
        year(2026, "12.00", { cdi: "10.00", ibovespa: null }),
      ],
      ["portfolio", "cdi", "ibovespa"],
    );
    expect(rows.map((r) => r.year)).toEqual([2026, 2025]);
    expect(rows[0].indexes).toEqual({ cdi: { pct: "10.00", ahead: "2.00" } });
    expect(rows[1].indexes).toEqual({
      cdi: { pct: "10.50", ahead: "-2.50" },
      ibovespa: { pct: "-2.00", ahead: "10.00" },
    });
  });

  it("escreve a diferença em pontos percentuais", () => {
    expect(formatPoints("2.00", false)).toBe("+2,00 p.p.");
    expect(formatPoints("-2.50", false)).toBe("-2,50 p.p.");
    expect(formatPoints("2.00", true)).not.toMatch(/2/);
  });
});

describe("ativos para comparar", () => {
  it("aceita o código digitado e recusa repetido, inválido e o quarto", () => {
    expect(addCompared([], " petr4 ")).toEqual({ codes: ["PETR4"] });
    expect(addCompared(["BTC"], "btc")).toEqual({ problem: "BTC já está no gráfico." });
    expect(addCompared([], "^BVSP")).toHaveProperty("problem");
    expect(addCompared(["A", "B", "C"], "D")).toHaveProperty("problem");
  });

  it("entra na tabela de anos com a diferença, e o ano sem preço fica de fora", () => {
    const year = (n: number) => ({
      year: n,
      portfolio: "12.00",
      cdi: null,
      gain: "0.00",
      income: "0.00",
    });
    const asset = { code: "BTC", values: [], total: "9.00", years: [{ year: 2026, pct: "9.00" }] };
    const rows = yearComparisons([year(2025), year(2026)], [assetKey("BTC")], [asset]);
    expect(rows.map((r) => r.indexes)).toEqual([
      { "ativo:BTC": { pct: "9.00", ahead: "3.00" } },
      {},
    ]);
  });
});
