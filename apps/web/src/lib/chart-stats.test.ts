import { describe, expect, it } from "vitest";

import {
  amountStats,
  budgetStats,
  cashflowStats,
  gainStats,
  outlookParts,
  periodChange,
  returnStats,
  tradeStats,
  yieldStats,
  rollingAverages,
} from "./chart-stats";

const point = (date: string, invested: string, gain: string, income: string) => ({
  date,
  invested,
  gain,
  income,
});

describe("amountStats", () => {
  it("soma, tira a média desde o primeiro mês com valor e acha o melhor", () => {
    const rows = [
      { key: "2026-01", amount: "0.00" },
      { key: "2026-02", amount: "10.00" },
      { key: "2026-03", amount: "0.00" },
      { key: "2026-04", amount: "20.01" },
    ];

    expect(amountStats(rows)).toEqual({
      total: "30.01",
      months: 3,
      average: "10.00",
      best: { key: "2026-04", amount: "20.01" },
    });
  });

  it("sem nenhum valor não há estatística", () => {
    expect(amountStats([{ key: "2026-01", amount: "0.00" }])).toBeNull();
    expect(amountStats([])).toBeNull();
  });
});

describe("tradeStats", () => {
  it("separa compras, vendas e o aporte líquido por mês", () => {
    const flows = [
      { month: "2026-01", bought: "0.00", sold: "0.00" },
      { month: "2026-02", bought: "100.00", sold: "0.00" },
      { month: "2026-03", bought: "0.00", sold: "40.00" },
    ];

    expect(tradeStats(flows)).toEqual({
      bought: "100.00",
      sold: "40.00",
      net: "60.00",
      netAverage: "30.00",
      months: 2,
    });
  });

  it("sem movimento não há estatística", () => {
    expect(tradeStats([{ month: "2026-01", bought: "0.00", sold: "0.00" }])).toBeNull();
  });
});

describe("cashflowStats", () => {
  it("médias só dos meses com movimento", () => {
    const flows = [
      { income: "0.00", expense: "0.00" },
      { income: "1000.00", expense: "600.00" },
      { income: "1000.00", expense: "1200.00" },
    ];

    expect(cashflowStats(flows)).toEqual({
      months: 2,
      income: "1000.00",
      expense: "900.00",
      net: "100.00",
      positive: 1,
    });
  });

  it("sem movimento não há estatística", () => {
    expect(cashflowStats([])).toBeNull();
  });
});

describe("budgetStats", () => {
  it("total, média, mês mais pesado e quantos estouram o orçamento", () => {
    const rows = [
      { month: "2026-12", total: "100.00", hasBudget: true, over: false },
      { month: "2027-01", total: "300.00", hasBudget: true, over: true },
      { month: "2027-02", total: "200.00", hasBudget: false, over: false },
    ];

    expect(budgetStats(rows)).toEqual({
      total: "600.00",
      average: "200.00",
      heaviest: { key: "2027-01", amount: "300.00" },
      withBudget: 2,
      over: 1,
    });
  });
});

describe("yieldStats", () => {
  it("ignora meses sem saldo informado e conta quantos são", () => {
    const months = [
      { month: "2026-09", amount: "0.00", known: false },
      { month: "2026-10", amount: "-5.00", known: true },
      { month: "2026-11", amount: "25.00", known: true },
    ];

    expect(yieldStats(months)).toEqual({
      total: "20.00",
      average: "10.00",
      known: 2,
      unknown: 1,
      best: { key: "2026-11", amount: "25.00" },
      worst: { key: "2026-10", amount: "-5.00" },
    });
  });

  it("sem nenhum saldo informado não há estatística", () => {
    expect(yieldStats([{ month: "2026-09", amount: "0.00", known: false }])).toBeNull();
  });
});

describe("periodChange", () => {
  it("compara o fim do período com o começo", () => {
    const points = [
      { ...point("2026-01-02", "100.00", "10.00", "1.00"), contributed: "100.00" },
      // Vendeu com lucro: o aplicado cai pelo custo, o dinheiro novo pelo que voltou.
      { ...point("2026-02-02", "150.00", "-5.00", "4.50"), contributed: "130.00" },
    ];

    expect(periodChange(points)).toEqual({
      since: "2026-01-02",
      contributed: "30.00",
      invested: "50.00",
      gain: "-15.00",
      income: "3.50",
    });
  });

  it("com um ponto só não há variação", () => {
    expect(
      periodChange([{ ...point("2026-01-02", "1.00", "0.00", "0.00"), contributed: "1.00" }]),
    ).toBeNull();
  });
});

describe("gainStats", () => {
  it("acha o mês em que o ganho mais subiu e o que mais caiu", () => {
    const ends = [
      point("2026-01-31", "100.00", "0.00", "0.00"),
      point("2026-02-27", "100.00", "30.00", "0.00"),
      point("2026-03-31", "100.00", "10.00", "0.00"),
    ];

    expect(gainStats(ends)).toEqual({
      best: { key: "2026-02", amount: "30.00" },
      worst: { key: "2026-03", amount: "-20.00" },
    });
  });

  it("sem dois fins de mês não há comparação", () => {
    expect(gainStats([point("2026-01-31", "1.00", "0.00", "0.00")])).toBeNull();
  });
});

describe("returnStats", () => {
  it("conta meses positivos e acima do CDI e acha melhor e pior", () => {
    const months = [
      { month: "2026-01", portfolio: "2.50", cdi: "1.00" },
      { month: "2026-02", portfolio: "-3.10", cdi: "0.90" },
      { month: "2026-03", portfolio: "0.50", cdi: null },
    ];

    expect(returnStats(months)).toEqual({
      months: 3,
      positive: 2,
      withCdi: 2,
      aboveCdi: 1,
      best: { key: "2026-01", amount: "2.50" },
      worst: { key: "2026-02", amount: "-3.10" },
    });
  });

  it("sem meses não há estatística", () => {
    expect(returnStats([])).toBeNull();
  });
});

describe("outlookParts", () => {
  it("soma o real, o estimado e o anunciado sem misturar", () => {
    const months = [
      { recorded: "8.00", estimated: "5.00", announced: "0.00" },
      { recorded: "0.00", estimated: "0.00", announced: "12.35" },
    ];

    expect(outlookParts(months)).toEqual({
      recorded: "8.00",
      estimated: "5.00",
      announced: "12.35",
    });
  });

  it("sem meses, tudo zero", () => {
    expect(outlookParts([])).toEqual({ recorded: "0.00", estimated: "0.00", announced: "0.00" });
  });
});

describe("rollingAverages", () => {
  it("averages the twelve months ending at each month, fewer at the start", () => {
    const months = ["10.00", "20.00", "30.00"].map((amount, i) => ({
      key: `2026-0${i + 1}`,
      amount,
    }));

    expect(rollingAverages(months)).toEqual([
      { amount: "10.00", months: 1 },
      { amount: "15.00", months: 2 },
      { amount: "20.00", months: 3 },
    ]);
  });

  it("drops what is older than twelve months", () => {
    const months = Array.from({ length: 13 }, (_, i) => ({
      key: String(i),
      amount: i === 0 ? "120.00" : "12.00",
    }));

    expect(rollingAverages(months).at(-1)).toEqual({ amount: "12.00", months: 12 });
    expect(rollingAverages(months)[11]).toEqual({ amount: "21.00", months: 12 });
  });
});
