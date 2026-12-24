import { describe, expect, it } from "vitest";

import type { CostGap } from "./api";
import { doubtText, gapIn, gapLines, gapUpTo } from "./cost-gaps";

const gap = (over: Partial<CostGap> = {}): CostGap => ({
  ticker: "VOO",
  trade_date: "2026-03-10",
  kind: "shortfall",
  ...over,
});

describe("gapLines", () => {
  it("uma linha por ativo e motivo, com a venda mais antiga", () => {
    expect(
      gapLines([
        gap(),
        gap({ ticker: "ITSA4", kind: "cost" }),
        gap({ trade_date: "2026-05-11" }),
        gap({ trade_date: "2026-06-10" }),
      ]),
    ).toEqual([
      {
        ticker: "VOO",
        kind: "shortfall",
        text: "3 vendas, a primeira em 10/03/2026. Vendeu mais do que havia lançado: falta uma compra antes.",
      },
      {
        ticker: "ITSA4",
        kind: "cost",
        text: "venda de 10/03/2026. Há bonificação, subscrição ou direito sem o custo informado.",
      },
    ]);
    expect(gapLines([])).toEqual([]);
  });
});

describe("gapIn e gapUpTo", () => {
  it("o lucro isento olha o próprio ano; o imposto do exterior, até o ano", () => {
    const gaps = [gap({ trade_date: "2025-03-10" })];

    expect([gapIn(gaps, 2024), gapIn(gaps, 2025), gapIn(gaps, 2026)]).toEqual([false, true, false]);
    expect([gapUpTo(gaps, 2024), gapUpTo(gaps, 2025), gapUpTo(gaps, 2026)]).toEqual([
      false,
      true,
      true,
    ]);
  });
});

describe("doubtText", () => {
  it("separa o mês da venda do que só herda o prejuízo", () => {
    expect(doubtText({ cost_pending: true, uncertain: true })).toContain("deste mês");
    expect(doubtText({ cost_pending: false, uncertain: true })).toContain("Um mês anterior");
    expect(doubtText({ cost_pending: false, uncertain: false })).toBeNull();
  });
});
