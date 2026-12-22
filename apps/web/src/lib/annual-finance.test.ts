import { describe, expect, it } from "vitest";

import { annualFinance } from "./annual-finance";
import type { FinanceMonthFlow } from "./finance";

function flow(month: string, income: string, expense: string, currency = "BRL"): FinanceMonthFlow {
  return { month, income, expense, currency } as FinanceMonthFlow;
}

/** 2025: seis meses com movimento; os outros seis vêm zerados, como a API manda. */
const FLOWS_2025: FinanceMonthFlow[] = [
  flow("2025-01", "5000.00", "3000.00"),
  flow("2025-02", "5000.00", "2000.00"),
  flow("2025-03", "5000.00", "6000.00"),
  flow("2025-04", "5000.00", "4000.00"),
  flow("2025-05", "5000.00", "3000.00"),
  flow("2025-06", "5000.00", "4000.00"),
  ...["07", "08", "09", "10", "11", "12"].map((m) => flow(`2025-${m}`, "0.00", "0.00")),
];
const CATEGORIES = [
  { category_id: "mercado", total: "6000.00" },
  { category_id: null, total: "3000.00" },
  { category_id: "lazer", total: "2000.00" },
  { category_id: "casa", total: "1000.00" },
  { category_id: "saude", total: "500.00" },
  { category_id: "outros", total: "500.00" },
  { category_id: "zerada", total: "0.00" },
];

describe("annualFinance", () => {
  const report = annualFinance({
    year: 2025,
    today: "2026-12-22",
    flows: FLOWS_2025,
    previousFlows: null,
    categories: CATEGORIES,
  });

  it("soma o ano em centavos e calcula a taxa de poupança", () => {
    expect(report).not.toBeNull();
    expect(report?.partial).toBe(false);
    expect(report?.income).toBe("30000.00");
    expect(report?.expense).toBe("22000.00");
    expect(report?.saved).toBe("8000.00");
    expect(report?.rate).toBe("26.7");
  });

  it("destaca o mês mais caro e o mais leve só entre os meses com movimento", () => {
    expect(report?.priciest).toEqual({ month: "2025-03", amount: "6000.00" });
    expect(report?.lightest).toEqual({ month: "2025-02", amount: "2000.00" });
  });

  it("conta os meses no azul e a média sobre os meses com movimento", () => {
    expect(report?.closedActive).toBe(6);
    expect(report?.blueMonths).toBe(5);
    expect(report?.averageExpense).toBe("3666.67");
  });

  it("monta o ranking das categorias com a fatia de cada uma, sem as zeradas", () => {
    expect(report?.topCategories).toHaveLength(5);
    expect(report?.topCategories[0]).toEqual({
      categoryId: "mercado",
      total: "6000.00",
      share: "46.15",
    });
    expect(report?.topCategories[1].categoryId).toBeNull();
    expect(report?.categoriesTotal).toBe("13000.00");
  });

  it("ano sem movimento em reais não tem retrospectiva", () => {
    const none = annualFinance({
      year: 2025,
      today: "2026-12-22",
      flows: [flow("2025-01", "0.00", "0.00"), flow("2025-02", "10.00", "5.00", "USD")],
      previousFlows: null,
      categories: [],
    });
    expect(none).toBeNull();
  });

  it("moeda estrangeira e meses de outro ano ficam de fora", () => {
    const mixed = annualFinance({
      year: 2025,
      today: "2026-12-22",
      flows: [
        flow("2025-01", "100.00", "40.00"),
        flow("2025-01", "999.00", "999.00", "USD"),
        flow("2024-12", "777.00", "777.00"),
      ],
      previousFlows: null,
      categories: [],
    });
    expect(mixed?.income).toBe("100.00");
    expect(mixed?.expense).toBe("40.00");
    expect(mixed?.months).toHaveLength(1);
  });

  it("com um só mês de gasto não escolhe mais caro nem mais leve", () => {
    const one = annualFinance({
      year: 2025,
      today: "2026-12-22",
      flows: [flow("2025-05", "100.00", "40.00")],
      previousFlows: null,
      categories: [],
    });
    expect(one?.priciest).toBeNull();
    expect(one?.lightest).toBeNull();
    expect(one?.averageExpense).toBe("40.00");
  });

  it("gastar mais do que entrou dá sobra negativa", () => {
    const red = annualFinance({
      year: 2025,
      today: "2026-12-22",
      flows: [flow("2025-05", "100.00", "250.00")],
      previousFlows: null,
      categories: [],
    });
    expect(red?.saved).toBe("-150.00");
    expect(red?.blueMonths).toBe(0);
  });

  it("sem receita não há taxa de poupança", () => {
    const noIncome = annualFinance({
      year: 2025,
      today: "2026-12-22",
      flows: [flow("2025-05", "0.00", "250.00")],
      previousFlows: null,
      categories: [],
    });
    expect(noIncome?.rate).toBeNull();
  });
});

describe("annualFinance: ano em curso", () => {
  const flows = [
    flow("2026-01", "5000.00", "3000.00"),
    flow("2026-02", "5000.00", "4000.00"),
    flow("2026-03", "5000.00", "1000.00"),
    // mês em curso, incompleto
    flow("2026-04", "2000.00", "100.00"),
    // meses que ainda não chegaram
    ...["05", "06", "07", "08", "09", "10", "11", "12"].map((m) =>
      flow(`2026-${m}`, "0.00", "0.00"),
    ),
  ];
  const report = annualFinance({
    year: 2026,
    today: "2026-04-10",
    flows,
    previousFlows: [flow("2025-01", "1.00", "1.00")],
    categories: [],
  });

  it("vai só até o mês de hoje e avisa que o ano não acabou", () => {
    expect(report?.partial).toBe(true);
    expect(report?.months.map((m) => m.month)).toEqual([
      "2026-01",
      "2026-02",
      "2026-03",
      "2026-04",
    ]);
    expect(report?.income).toBe("17000.00");
    expect(report?.expense).toBe("8100.00");
  });

  it("o mês em curso fica fora dos destaques e da média", () => {
    expect(report?.closedActive).toBe(3);
    expect(report?.priciest).toEqual({ month: "2026-02", amount: "4000.00" });
    expect(report?.lightest).toEqual({ month: "2026-03", amount: "1000.00" });
    expect(report?.averageExpense).toBe("2666.67");
  });

  it("não compara com o ano anterior enquanto o ano não acaba", () => {
    expect(report?.previous).toBeNull();
  });

  it("um ano que ainda não começou não tem retrospectiva", () => {
    expect(
      annualFinance({
        year: 2027,
        today: "2026-04-10",
        flows: [],
        previousFlows: null,
        categories: [],
      }),
    ).toBeNull();
  });
});

describe("annualFinance: ano anterior", () => {
  it("compara com o ano anterior inteiro quando há movimento nele", () => {
    const report = annualFinance({
      year: 2025,
      today: "2026-12-22",
      flows: FLOWS_2025,
      previousFlows: [flow("2024-03", "4000.00", "1000.00"), flow("2024-04", "4000.00", "2000.00")],
      categories: [],
    });
    expect(report?.previous).toEqual({
      year: 2024,
      income: "8000.00",
      expense: "3000.00",
      saved: "5000.00",
    });
  });

  it("ano anterior sem movimento não vira comparação", () => {
    const report = annualFinance({
      year: 2025,
      today: "2026-12-22",
      flows: FLOWS_2025,
      previousFlows: [flow("2024-03", "0.00", "0.00")],
      categories: [],
    });
    expect(report?.previous).toBeNull();
  });
});
