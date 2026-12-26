import { describe, expect, it } from "vitest";

import { sumMoney } from "./decimal";
import type { AssetGoal, MagicAsset, MagicBasis } from "./api";
import {
  basisExplanation,
  classCountsOf,
  filterAssets,
  goalStepText,
  goalsSummary,
  isReached,
  levelMeaning,
  magicInReais,
  magicSummary,
  milestones,
  parseSteps,
  sortAssets,
} from "./magic";

function basis(extra: Partial<MagicBasis> = {}): MagicBasis {
  return {
    income_per_unit: "0.075",
    magic_number: 160,
    missing_quantity: "60",
    missing_cost: "720.00",
    income: "7.50",
    progress_pct: "62.50",
    level: 0,
    next_level: null,
    round_level: null,
    ...extra,
  };
}

function asset(
  ticker: string,
  year: MagicBasis | null,
  extra: Partial<MagicAsset> = {},
): MagicAsset {
  return {
    ticker,
    currency: "BRL",
    asset_class: "fiis",
    quantity: "100",
    price: "12",
    price_source: "quote",
    months_paid: 3,
    last_paid_on: "2026-03-15",
    bases: { year_average: year, twelve_months: null, last_payment: null },
    months: [],
    goal: null,
    ...extra,
  };
}

function goal(extra: Partial<AssetGoal> = {}): AssetGoal {
  return {
    kind: "value",
    steps: [
      { target: "1000", reached: true },
      { target: "5000", reached: false },
    ],
    current: "1200.00",
    active: "5000",
    progress_pct: "24.00",
    missing: "3800.00",
    missing_quantity: "317",
    missing_cost: "3800.00",
    done: false,
    ...extra,
  };
}

const reached = basis({
  magic_number: 80,
  missing_quantity: "0",
  missing_cost: "0.00",
  progress_pct: "125.00",
});
const far = basis({ missing_cost: "9000.00", progress_pct: "10.00" });

describe("magic number lists", () => {
  const list = [
    asset("ZZZZ11", far),
    asset("BBBB11", null),
    asset("AAAA11", reached),
    asset("MMMM11", basis()),
    asset("VOO", basis(), { currency: "USD", asset_class: "etfs_exterior" }),
  ];

  it("filters by currency and class and counts the classes", () => {
    expect(filterAssets(list, { currency: "USD", assetClass: null }).map((a) => a.ticker)).toEqual([
      "VOO",
    ]);
    expect(classCountsOf(list, "BRL")).toEqual([{ key: "fiis", name: "FIIs", count: 4 }]);
  });

  it("counts a created class apart from its base and adds up both currencies in reais", () => {
    const [first, ...rest] = list;
    const mine = [{ ...first, custom_class: { id: "c1", name: "FIIs de papel" } }, ...rest];
    expect(classCountsOf(mine, "BRL")).toEqual([
      { key: "fiis", name: "FIIs", count: 3 },
      { key: "c1", name: "FIIs de papel", count: 1 },
    ]);
    const usd = list.find((a) => a.currency === "USD");
    const converted = usd && magicInReais(usd, "2.0000");
    expect(converted?.bases.year_average?.income).toBe(
      usd?.bases.year_average && sumMoney(Array(2).fill(usd.bases.year_average.income)),
    );
  });

  it("sorts by code, closest and cheapest, leaving assets without a number at the end", () => {
    const brl = filterAssets(list, { currency: "BRL", assetClass: null });
    const order = (sort: Parameters<typeof sortAssets>[1]) =>
      sortAssets(brl, sort, "year_average").map((a) => a.ticker);

    expect(order("ticker")).toEqual(["AAAA11", "BBBB11", "MMMM11", "ZZZZ11"]);
    expect(order("closest")).toEqual(["AAAA11", "MMMM11", "ZZZZ11", "BBBB11"]);
    expect(order("cheapest")).toEqual(["MMMM11", "ZZZZ11", "AAAA11", "BBBB11"]);
  });

  it("sums what is missing and what the holdings pay", () => {
    const brl = filterAssets(list, { currency: "BRL", assetClass: null });

    expect(magicSummary(brl, "year_average")).toEqual({
      withNumber: 3,
      reached: 1,
      missingCost: "9720.00",
      income: "22.50",
    });
    expect(isReached(reached)).toBe(true);
    expect(isReached(null)).toBe(false);
  });
});

describe("goals", () => {
  it("sums only what is still missing", () => {
    const done = goal({ done: true, active: null, missing_cost: "0.00" });
    const list = [
      asset("A11", null, { goal: goal() }),
      asset("B11", null, { goal: done }),
      asset("C11", null, { goal: goal({ missing_cost: null }) }),
      asset("D11", null),
    ];

    expect(goalsSummary(list)).toEqual({ total: 3, done: 1, missingCost: "3800.00" });
  });

  it("says which step is in force", () => {
    expect(goalStepText(goal())).toBe("etapa 2 de 2");
    expect(goalStepText(goal({ done: true }))).toBe("todas as etapas alcançadas");
    expect(goalStepText(goal({ steps: [{ target: "5", reached: false }] }))).toBe("meta única");
  });

  it("reads the typed steps, in order and without repeats", () => {
    expect(parseSteps("value", ["10.000", "", "5.000,50", "10000"])).toEqual({
      steps: ["5000.50", "10000"],
    });
    expect(parseSteps("quantity", ["1.000", "50"])).toEqual({ steps: ["50", "1000"] });
    expect(parseSteps("value", ["R$ 5.000"])).toEqual({ steps: ["5000"] });
  });

  it("explains what is wrong with the typed steps", () => {
    expect(parseSteps("quantity", ["", " "])).toEqual({ error: "Informe pelo menos uma etapa." });
    expect(parseSteps("value", ["abc"])).toMatchObject({ error: expect.stringContaining("abc") });
    expect(parseSteps("value", ["1,001"])).toMatchObject({ error: expect.any(String) });
    expect(parseSteps("quantity", ["0"])).toEqual({
      error: "Cada etapa precisa ser maior que zero.",
    });
    expect(
      parseSteps(
        "quantity",
        Array.from({ length: 11 }, (_, i) => String(i + 1)),
      ),
    ).toEqual({ error: "A meta tem no máximo 10 etapas." });
  });
});

describe("bases", () => {
  it("explains the year average with the current month as divisor", () => {
    expect(basisExplanation("year_average", "2026-12")).toContain("÷ 12");
    expect(basisExplanation("year_average", "2026-04")).toContain("÷ 4");
  });
});

describe("milestones", () => {
  it("lista os ativos com todas as etapas alcançadas e os que chegaram ao número mágico", () => {
    const assets = [
      asset("BBBB11", basis({ missing_quantity: "0" }), { goal: goal({ done: true }) }),
      asset("AAAA11", basis({ missing_quantity: "0" })),
      asset("CCCC11", basis(), { goal: goal({ done: false }) }),
      asset("DDDD11", null),
    ];

    expect(milestones(assets, "year_average")).toEqual({
      goalsDone: ["BBBB11"],
      magicReached: ["AAAA11", "BBBB11"],
    });
  });
});

describe("níveis", () => {
  it("diz quantas cotas o rendimento compra, por mês ou por pagamento", () => {
    expect(levelMeaning(6, "year_average")).toBe("compra 6 cotas por mês");
    expect(levelMeaning(1, "twelve_months")).toBe("compra 1 cota por mês");
    expect(levelMeaning(5, "last_payment")).toBe("compra 5 cotas por pagamento");
  });
});
