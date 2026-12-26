import { describe, expect, it } from "vitest";

import { incomeGoal, monthsText } from "./income-goal";

const BILLS = [
  { id: "luz", name: "Luz", amount: "200.00" },
  { id: "aluguel", name: "Aluguel", amount: "1500.00" },
  { id: "internet", name: "Internet", amount: "100.00" },
];
const goal = (over: Partial<Parameters<typeof incomeGoal>[0]> = {}) =>
  incomeGoal({
    bills: BILLS,
    billId: "luz",
    perMonth: "150.00",
    yearlyPct: "12.00",
    saving: "1000.00",
    ...over,
  });

describe("incomeGoal", () => {
  it("soma as contas mais baratas e diz quanto falta investir", () => {
    // 1% ao mês: faltam R$ 150 por mês, que pedem R$ 15.000 a mais.
    expect(goal()).toMatchObject({ needed: "300.00", missing: "150.00", capital: 15000 });
  });

  it("conta os meses guardando e reinvestindo os proventos", () => {
    // De 15.000 para 30.000: 15.000 × 1,01^n + 1.000 × ((1,01^n − 1) ÷ 0,01) ≥ 30.000 → 13 meses.
    expect(goal()?.months).toBe(13);
    expect(goal({ perMonth: "0.00", saving: "0.00" })?.months).toBeNull();
  });

  it("não simula conta já paga, desconhecida ou sem rendimento", () => {
    expect(goal({ billId: "internet" })).toBeNull();
    expect(goal({ billId: "outra" })).toBeNull();
    expect(goal({ yearlyPct: "0.00" })).toBeNull();
  });
});

describe("monthsText", () => {
  it("fala em anos e meses", () => {
    expect([0, 1, 8, 12, 38].map(monthsText)).toEqual([
      "menos de 1 mês",
      "1 mês",
      "8 meses",
      "1 ano",
      "3 anos e 2 meses",
    ]);
  });
});
