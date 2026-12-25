import { describe, expect, it } from "vitest";

import { chanceOf } from "./chance";
import { type Plan, runPlan } from "./scenario";

const PLAN: Plan = {
  start: "10000.00",
  monthly: "500.00",
  raisePct: "4",
  oneOffs: [{ month: 6, kind: "in", amount: "1000.00" }],
  withdraw: "0.00",
  withdrawFrom: 0,
  stopWhenWithdrawing: true,
  inflationPct: "4",
  feePct: "0.5",
  tax: "none",
  months: 120,
};
const exact = () => {
  const { points } = runPlan(PLAN, "10");
  return Number(points[120].real);
};

describe("chance de bater a meta", () => {
  it("sem oscilação, dá o mesmo que o simulador", () => {
    const { low, middle, high } = chanceOf(PLAN, "10", "0", "1");
    expect(middle / exact()).toBeCloseTo(1, 3);
    expect(low).toBeCloseTo(high, 2);
  });

  it("sem oscilação, a chance é tudo ou nada", () => {
    expect(chanceOf(PLAN, "10", "0", String(exact() * 0.99)).pct).toBe(100);
    expect(chanceOf(PLAN, "10", "0", String(exact() * 1.01)).pct).toBe(0);
  });

  it("com oscilação, a faixa abre e a chance fica no meio", () => {
    const { low, middle, high, pct } = chanceOf(PLAN, "10", "15", String(exact()));
    expect(low).toBeLessThan(middle);
    expect(high).toBeGreaterThan(middle);
    expect(pct).toBeGreaterThan(25);
    expect(pct).toBeLessThan(65);
  });

  it("os mesmos números dão sempre a mesma resposta", () => {
    expect(chanceOf(PLAN, "10", "15", "100000")).toEqual(chanceOf(PLAN, "10", "15", "100000"));
  });

  it("quem gasta mais do que rende fica sem nada, nunca negativo", () => {
    const plan = { ...PLAN, monthly: "0.00", withdraw: "2000.00", withdrawFrom: 1 };
    expect(chanceOf(plan, "5", "10", "1")).toMatchObject({ pct: 0, high: 0 });
  });
});
