import { describe, expect, it } from "vitest";

import { monthBalance, spentInMonth } from "./budget-month";

describe("spentInMonth", () => {
  it("soma o gasto de todas as categorias", () => {
    expect(spentInMonth([{ spent: "1000.00" }, { spent: "300.50" }, { spent: "0.25" }])).toBe(
      "1300.75",
    );
  });

  it("sem categoria não gastou nada", () => {
    expect(spentInMonth([])).toBe("0.00");
  });
});

describe("monthBalance", () => {
  it("sobrou: receita maior que o gasto", () => {
    expect(monthBalance("5000.00", "3750.00")).toEqual({
      kind: "left",
      amount: "1250.00",
      share: "25.0",
    });
  });

  it("faltou: gasto maior que a receita, sem sinal no valor", () => {
    expect(monthBalance("1000.00", "1250.00")).toEqual({
      kind: "short",
      amount: "250.00",
      share: "25.0",
    });
  });

  it("zerou: conta como sobrou, com 0", () => {
    expect(monthBalance("100.00", "100.00")).toEqual({
      kind: "left",
      amount: "0.00",
      share: "0.0",
    });
  });

  it("sem receita no mês não tem porcentagem", () => {
    expect(monthBalance("0.00", "80.00")).toEqual({ kind: "short", amount: "80.00", share: null });
  });

  it("não perde centavos", () => {
    expect(monthBalance("0.30", "0.10")).toMatchObject({ kind: "left", amount: "0.20" });
  });
});
