import { describe, expect, it } from "vitest";

import type { ContributionMonth } from "./api";
import { averageContribution, contributionSummary, monthOutcome } from "./contribution-plan";

const month = (name: string, planned: string | null, done: string): ContributionMonth => ({
  month: name,
  planned,
  done,
  stocks: done,
  holdings: "0.00",
});

describe("monthOutcome", () => {
  it("diz quanto falta, se cumpriu ou se não havia plano", () => {
    expect(monthOutcome(month("2026-01", "1000.00", "600.00"))).toEqual({
      kind: "short",
      amount: "400.00",
    });
    expect(monthOutcome(month("2026-01", "1000.00", "1000.00"))).toEqual({ kind: "kept" });
    expect(monthOutcome(month("2026-01", null, "600.00"))).toEqual({ kind: "no_plan" });
  });

  it("mês em que saiu mais do que entrou falta o plano e o que saiu", () => {
    expect(monthOutcome(month("2026-01", "1000.00", "-250.00"))).toEqual({
      kind: "short",
      amount: "1250.00",
    });
  });
});

describe("contributionSummary", () => {
  const months = [
    month("2026-01", null, "0.00"),
    month("2026-02", "1000.00", "1200.00"),
    month("2026-03", "1000.00", "300.00"),
    month("2026-04", "1000.00", "0.00"),
  ];

  it("conta só os meses fechados que tinham plano: o mês em curso ainda pode cumprir", () => {
    expect(contributionSummary(months)).toEqual({
      current: months[3],
      past: [months[2], months[1], months[0]],
      planned: 2,
      kept: 1,
    });
  });

  it("sem meses, nada", () => {
    expect(contributionSummary([])).toBeNull();
  });
});

describe("averageContribution", () => {
  it("divide pelos meses desde o primeiro movimento, contando os parados no meio", () => {
    const months = [
      month("2026-08", null, "0.00"),
      month("2026-09", null, "900.00"),
      month("2026-10", null, "0.00"),
      month("2026-11", null, "600.00"),
    ];
    expect(averageContribution(months)).toEqual({ perMonth: "500.00", months: 3 });
  });

  it("vender para aplicar na renda fixa se anula, mas o mês conta como movimento", () => {
    const swap = { done: "0.00", stocks: "-700.00", holdings: "700.00" };
    const next = { done: "300.00", stocks: "0.00", holdings: "300.00" };
    expect(averageContribution([swap, next])).toEqual({ perMonth: "150.00", months: 2 });
  });

  it("sem movimento, ou se saiu mais do que entrou, não sugere", () => {
    expect(averageContribution([])).toBeNull();
    expect(averageContribution([month("2026-11", null, "0.00")])).toBeNull();
    expect(
      averageContribution([month("2026-10", null, "100.00"), month("2026-11", null, "-200.00")]),
    ).toBeNull();
  });
});
