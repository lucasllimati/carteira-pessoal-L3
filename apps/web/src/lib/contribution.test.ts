import { describe, expect, it } from "vitest";

import type { AssetGoal, MagicAsset, MagicBasis } from "./api";
import { planContribution } from "./contribution";

function basis(missing: string, incomePerUnit = "0.10"): MagicBasis {
  return {
    income_per_unit: incomePerUnit,
    magic_number: 100,
    missing_quantity: missing,
    missing_cost: null,
    income: "0.00",
    progress_pct: "50.00",
    level: 0,
    next_level: null,
    round_level: null,
  };
}

function goal(missing: string | null, extra: Partial<AssetGoal> = {}): AssetGoal {
  return {
    kind: "quantity",
    steps: [{ target: "100", reached: false }],
    current: "50",
    active: "100",
    progress_pct: "50.00",
    missing,
    missing_quantity: missing,
    missing_cost: null,
    done: false,
    ...extra,
  };
}

function asset(ticker: string, price: string | null, extra: Partial<MagicAsset> = {}): MagicAsset {
  return {
    ticker,
    currency: "BRL",
    asset_class: "fiis",
    quantity: "50",
    price,
    price_source: "quote",
    months_paid: 3,
    last_paid_on: "2026-03-15",
    bases: { year_average: null, twelve_months: null, last_payment: null },
    months: [],
    goal: null,
    ...extra,
  };
}

const magic = (ticker: string, price: string, missing: string, income = "0.10") =>
  asset(ticker, price, {
    bases: { year_average: basis(missing, income), twelve_months: null, last_payment: null },
  });

const plan = (assets: MagicAsset[], amount: string, target: "magic" | "goal" = "magic") =>
  planContribution(assets, { target, basis: "year_average", amount });

describe("planContribution", () => {
  it("completes the cheapest targets first and buys part of the next one", () => {
    const result = plan(
      [magic("AAAA11", "10.00", "100"), magic("BBBB11", "10.00", "10")],
      "355.00",
    );

    expect(result.items.map((i) => [i.ticker, i.units, i.cost, i.completes])).toEqual([
      ["BBBB11", "10", "100.00", true],
      ["AAAA11", "25", "250.00", false],
    ]);
    expect(result.items[1].remainingUnits).toBe("75");
    expect([result.spent, result.leftover, result.completed]).toEqual(["350.00", "5.00", 1]);
  });

  it("spends the leftover on a cheaper unit of a more distant target", () => {
    const result = plan([magic("CARA3", "80.00", "2"), magic("BARA11", "7.00", "100")], "175.00");

    expect(result.items.map((i) => [i.ticker, i.units])).toEqual([
      ["CARA3", "2"],
      ["BARA11", "2"],
    ]);
    expect(result.leftover).toBe("1.00");
  });

  it("never spends more than the amount, rounding the cost of each line up", () => {
    const result = plan([magic("AAAA11", "10.33333333", "5")], "30.00");

    expect(result.items[0].units).toBe("2");
    expect(result.items[0].cost).toBe("20.67");
    expect(result.leftover).toBe("9.33");
  });

  it("adds up the extra income of what would be bought", () => {
    const result = plan([magic("AAAA11", "10.00", "30", "0.083333")], "300.00");

    expect(result.items[0].extraIncome).toBe("2.50");
    expect(result.extraIncome).toBe("2.50");
  });

  it("ignores reached targets and assets without a price", () => {
    const result = plan(
      [magic("DONE11", "10.00", "0"), { ...magic("SEMP11", "10.00", "5"), price: null }],
      "100.00",
    );

    expect(result.items).toEqual([]);
    expect([result.targets, result.leftover]).toEqual([0, "100.00"]);
  });

  it("follows the active goal step, in whole units", () => {
    const result = plan(
      [
        asset("META3", "20.00", { goal: goal("2.5") }),
        asset("FEITA3", "20.00", { goal: goal("0", { done: true }) }),
        asset("SEM3", "20.00"),
      ],
      "100.00",
      "goal",
    );

    expect(result.items.map((i) => [i.ticker, i.units, i.completes])).toEqual([
      ["META3", "3", true],
    ]);
    expect(result.items[0].extraIncome).toBeNull();
    expect(result.targets).toBe(1);
  });

  it("buys nothing when the amount does not reach one unit", () => {
    const result = plan([magic("AAAA11", "10.00", "5")], "9.99");

    expect([result.items.length, result.spent, result.targets]).toEqual([0, "0.00", 1]);
  });
});

describe("planContribution com nível-alvo (item 13 do roadmap)", () => {
  const leveled = (ticker: string, price: string, quantity: string, next: string | null) =>
    asset(ticker, price, {
      quantity,
      bases: {
        year_average: {
          ...basis("50"),
          magic_number: 100,
          next_level:
            next === null
              ? null
              : {
                  level: 2,
                  quantity: "200",
                  missing_quantity: next,
                  missing_cost: "0.00",
                  progress_pct: "0",
                },
        },
        twelve_months: null,
        last_payment: null,
      },
    });

  it("próximo nível usa o que falta para o próximo degrau", () => {
    const result = planContribution([leveled("AAAA11", "10.00", "150", "50")], {
      target: "next",
      basis: "year_average",
      amount: "10000",
    });
    expect(result.items[0]).toMatchObject({ units: "50", cost: "500.00", completes: true });
  });

  it("nível escolhido pede nível × número mágico menos o que já tem", () => {
    const result = planContribution([leveled("AAAA11", "10.00", "150", "50")], {
      target: "magic",
      basis: "year_average",
      amount: "10000",
      level: 10,
    });
    // 10 × 100 = 1.000 cotas; tem 150 → faltam 850.
    expect(result.items[0]).toMatchObject({ units: "850", cost: "8500.00", completes: true });
  });

  it("nível já batido fica de fora", () => {
    const result = planContribution([leveled("AAAA11", "10.00", "150", "50")], {
      target: "magic",
      basis: "year_average",
      amount: "10000",
      level: 1,
    });
    expect(result.targets).toBe(0);
  });

  it("cota fracionária arredonda para cima o que falta", () => {
    const result = planContribution([leveled("AAAA11", "10.00", "150.5", "50")], {
      target: "magic",
      basis: "year_average",
      amount: "100000",
      level: 2,
    });
    expect(result.items[0]).toMatchObject({ units: "50" });
  });
});
