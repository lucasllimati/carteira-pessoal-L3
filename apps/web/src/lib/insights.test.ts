import { describe, expect, it } from "vitest";

import type { FinanceMonthFlow } from "./finance";
import {
  activeMonths,
  averageExpense,
  averageIncome,
  closedMonths,
  formatRate,
  gainSteps,
  monthsLabel,
  incomeCoverage,
  netWorth,
  realSpending,
  liquidReserve,
  reserveMonths,
  savingsRate,
  waterfallBars,
} from "./insights";

function flow(month: string, income: string, expense: string): FinanceMonthFlow {
  return { month, currency: "BRL", income, expense };
}

const TREND: FinanceMonthFlow[] = [
  flow("2026-06", "0.00", "0.00"),
  flow("2026-07", "4000.00", "2100.00"),
  flow("2026-08", "4000.00", "2500.00"),
  { month: "2026-08", currency: "USD", income: "10.00", expense: "0.00" },
  flow("2026-09", "4000.00", "4800.00"),
  flow("2026-10", "4200.00", "2600.00"),
  flow("2026-11", "1000.00", "300.00"),
];

describe("closedMonths", () => {
  it("keeps the currency and drops the month still open", () => {
    expect(closedMonths(TREND, "BRL", "2026-11").map((f) => f.month)).toEqual([
      "2026-06",
      "2026-07",
      "2026-08",
      "2026-09",
      "2026-10",
    ]);
  });
});

describe("savingsRate", () => {
  it("is what was left over the income of the closed months", () => {
    // entrou 16200, saiu 12000: guardou 4200 (25,9%)
    expect(savingsRate(closedMonths(TREND, "BRL", "2026-11"))).toBe("25.9");
  });
  it("is null without income", () => {
    expect(savingsRate([flow("2026-06", "0.00", "50.00")])).toBeNull();
  });
});

describe("averageIncome", () => {
  it("divide pelos meses com movimento, mesmo os que só tiveram gasto", () => {
    const flows = [
      flow("2026-07", "0.00", "0.00"),
      flow("2026-08", "3000.00", "0.00"),
      flow("2026-09", "0.00", "100.00"),
    ];

    expect(averageIncome(flows)).toBe("1500.00");
  });

  it("sem nada que entrou não há média", () => {
    expect(averageIncome([])).toBeNull();
    expect(averageIncome([flow("2026-09", "0.00", "100.00")])).toBeNull();
  });
});

describe("averageExpense", () => {
  it("averages only months with movement", () => {
    // jun sem movimento fica fora: 12000 / 4
    expect(averageExpense(closedMonths(TREND, "BRL", "2026-11"))).toBe("3000.00");
  });
  it("is null when nothing was spent", () => {
    expect(averageExpense([flow("2026-06", "0.00", "0.00")])).toBeNull();
  });
});

describe("reserveMonths", () => {
  it("measures the reserve in months of real spending", () => {
    expect(reserveMonths("12600.00", "3000.00")).toBe("4.2");
    expect(reserveMonths("12600.00", null)).toBeNull();
    expect(reserveMonths("12600.00", "0.00")).toBeNull();
  });
});

describe("realSpending", () => {
  it("is the one average every screen measures the reserve against", () => {
    // Meses fechados antes de novembro, em reais, só os com movimento: 3000 de média.
    const average = realSpending({ month: "2026-11", closed: TREND });
    expect(average).toBe("3000.00");
    expect(reserveMonths("12600.00", average)).toBe("4.2");
  });

  it("is null without the finance summary or any closed month", () => {
    expect(realSpending(null)).toBeNull();
    expect(realSpending({ month: "2026-06", closed: TREND })).toBeNull();
  });

  it("uses the 12 closed months, not the 6-month chart series", () => {
    // Um gasto de 7 meses atrás está nos meses fechados, mas não na série do gráfico.
    const closed = [
      { month: "2026-04", currency: "BRL" as const, income: "0.00", expense: "1200.00" },
    ];
    expect(realSpending({ month: "2026-11", closed })).toBe("1200.00");
  });
});

describe("incomeCoverage", () => {
  it("is the monthly income average over the monthly spending", () => {
    expect(incomeCoverage("360.00", "3000.00")).toBe("12.0");
    expect(incomeCoverage("0.00", "3000.00")).toBe("0.0");
    expect(incomeCoverage("360.00", null)).toBeNull();
  });
});

describe("netWorth", () => {
  it("adds investments, reserve and accounts and takes what the cards owe", () => {
    expect(
      netWorth({ investments: "8135.00", reserve: "5000.00", cash: "7819.25", cards: "-350.25" }),
    ).toEqual({
      total: "20604.00",
      parts: [
        { key: "investments", label: "Investimentos", amount: "8135.00" },
        { key: "reserve", label: "Reserva", amount: "5000.00" },
        { key: "cash", label: "Contas", amount: "7819.25" },
      ],
      debts: [{ key: "cards", label: "Faturas de cartão", amount: "350.25" }],
    });
  });
  it("leaves out the parts that are zero", () => {
    const result = netWorth({
      investments: "100.00",
      reserve: "0.00",
      cash: "0.00",
      cards: "0.00",
    });
    expect(result.parts.map((p) => p.key)).toEqual(["investments"]);
    expect(result.debts).toEqual([]);
    expect(result.total).toBe("100.00");
  });
  it("counts a card paid beyond the bill as an asset", () => {
    const result = netWorth({
      investments: "100.00",
      reserve: "0.00",
      cash: "0.00",
      cards: "40.00",
    });
    expect(result.parts.at(-1)).toEqual({
      key: "cards",
      label: "Crédito nos cartões",
      amount: "40.00",
    });
    expect(result.total).toBe("140.00");
  });
  it("moves an overdrawn account to the debts, out of the bar", () => {
    const result = netWorth({
      investments: "100.00",
      reserve: "0.00",
      cash: "-30.00",
      cards: "0.00",
    });
    expect(result.parts.map((p) => p.key)).toEqual(["investments"]);
    expect(result.debts).toEqual([{ key: "cash", label: "Contas no negativo", amount: "30.00" }]);
    expect(result.total).toBe("70.00");
  });
});

describe("activeMonths", () => {
  it("counts the months with any movement", () => {
    expect(activeMonths(closedMonths(TREND, "BRL", "2026-11"))).toBe(4);
  });
});

describe("formatRate", () => {
  it("shows one decimal and hides with the values", () => {
    expect(formatRate("25.9", false)).toBe("25,9%");
    expect(formatRate("-6.7", false)).toBe("-6,7%");
    expect(formatRate("25.9", true)).toBe("•••••");
  });
});

describe("monthsLabel", () => {
  it("is singular for one month", () => {
    expect(monthsLabel("1.0")).toBe("1 mês");
    expect(monthsLabel("4.2")).toBe("4,2 meses");
    expect(monthsLabel("0.5")).toBe("0,5 mês");
  });
});

describe("gainSteps", () => {
  it("adds the unrealized gain, the profit on sales and the income into the total gain", () => {
    expect(
      gainSteps({
        unrealized_profit: "1200.50",
        realized_profit: "-150.00",
        income_received: "300.00",
      }),
    ).toEqual({
      steps: [
        { key: "unrealized", label: "Resultado das posições", amount: "1200.50" },
        { key: "realized", label: "Lucro nas vendas", amount: "-150.00" },
        { key: "income", label: "Proventos recebidos", amount: "300.00" },
      ],
      total: "1350.50",
      withoutQuotes: false,
      missingQuotes: 0,
    });
  });
  it("leaves the unrealized gain out without quotes and says so", () => {
    const result = gainSteps({
      unrealized_profit: null,
      realized_profit: "10.00",
      income_received: "5.00",
    });
    expect(result.steps.map((s) => s.key)).toEqual(["realized", "income"]);
    expect(result.total).toBe("15.00");
    expect(result.withoutQuotes).toBe(true);
  });
});

describe("gainSteps with some quotes missing", () => {
  it("flags the gain as partial when some positions have no quote", () => {
    const result = gainSteps({
      unrealized_profit: "100.00",
      realized_profit: "0.00",
      income_received: "0.00",
      positions_without_quote: 2,
    });
    expect(result.withoutQuotes).toBe(false);
    expect(result.missingQuotes).toBe(2);
  });
});

describe("waterfallBars", () => {
  it("runs each step from the total before to the total after and ends at the total", () => {
    const { bars, top, bottom } = waterfallBars(["100.00", "-300.00", "50.00"]);

    expect(bars.map((b) => [b.low, b.high])).toEqual([
      [0, 100],
      [-200, 100],
      [-200, -150],
      [-150, 0],
    ]);
    expect([top, bottom]).toEqual([100, -200]);
  });
  it("keeps a scale when everything is zero", () => {
    const { top, bottom } = waterfallBars(["0.00"]);
    expect(top - bottom).toBeGreaterThan(0);
  });
});

describe("liquidReserve", () => {
  it("leaves out what only matures later", () => {
    expect(liquidReserve({ current_value: "30000.00", locked_value: "10000.00" })).toBe("20000.00");
    expect(liquidReserve({ current_value: "500.00", locked_value: "0.00" })).toBe("500.00");
  });
});
