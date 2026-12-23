import { describe, expect, it } from "vitest";

import {
  budgetComparison,
  budgetSplit,
  balanceGap,
  barsTotal,
  budgetText,
  recurrenceText,
  forecastMonthStatus,
  projectionMonthTotals,
  ruleRangeText,
  filterRules,
  suggestionName,
  calendarWeeks,
  latestMonth,
  nextDueDate,
  tabFromQuery,
  firstSteps,
  batchFileSummary,
  recurringSkippedText,
  rowStatus,
  categoryBars,
  owedSpending,
  topSpending,
  uncategorizedShare,
  currentMonth,
  institutionLabel,
  invoiceRemaining,
  monthResult,
  moneyPositions,
  shiftMonth,
  type CategoryTotal,
  type FinanceCategory,
  type FinanceMonthFlow,
} from "./finance";

const CATEGORIES: FinanceCategory[] = [
  { id: "food", kind: "expense", name: "Alimentação", fallback: false, neutral: false },
  { id: "home", kind: "expense", name: "Moradia", fallback: false, neutral: false },
  { id: "pay", kind: "income", name: "Salário", fallback: false, neutral: false },
];

function total(
  category_id: string | null,
  amount: string,
  kind: CategoryTotal["kind"] = "expense",
): CategoryTotal {
  return { category_id, kind, currency: "BRL", total: amount, count: 1 };
}

describe("shiftMonth", () => {
  it("crosses the year in both directions", () => {
    expect(shiftMonth("2026-12", 1)).toBe("2027-01");
    expect(shiftMonth("2026-01", -1)).toBe("2025-12");
    expect(shiftMonth("2026-05", 0)).toBe("2026-05");
  });

  it("formats the current month", () => {
    expect(currentMonth(new Date(2026, 10, 29))).toBe("2026-11");
  });
});

describe("categoryBars", () => {
  it("sorts by total with the uncategorized at the end and scales to the largest", () => {
    const bars = categoryBars(
      [
        total(null, "500.00"),
        total("food", "300.00"),
        total("home", "1200.00"),
        total("pay", "9000.00", "income"),
      ],
      CATEGORIES,
      "expense",
      "BRL",
    );

    expect(bars.map((b) => [b.label, b.width])).toEqual([
      ["Moradia", 100],
      ["Alimentação", 25],
      ["Sem categoria", 41.6],
    ]);
    expect(barsTotal(bars)).toBe("2000.00");
  });

  it("keeps a negative total (refund larger than spending) with an empty bar", () => {
    const [bar] = categoryBars([total("food", "-20.00")], CATEGORIES, "expense", "BRL");

    expect([bar.total, bar.width]).toEqual(["-20.00", 0]);
  });

  it("leaves out what was paid for someone else (D1), like the month's 'saiu'", () => {
    const withOwed: FinanceCategory[] = [
      ...CATEGORIES,
      {
        id: "owed",
        kind: "expense",
        name: "Para terceiros (a receber)",
        fallback: false,
        neutral: false,
      },
    ];
    const totals = [total("food", "300.00"), total("owed", "150.00")];

    const bars = categoryBars(totals, withOwed, "expense", "BRL");

    expect(bars.map((b) => b.label)).toEqual(["Alimentação"]);
    expect(barsTotal(bars)).toBe("300.00");
    expect(owedSpending(totals, withOwed, "BRL")).toBe("150.00");
  });

  it("treats a renamed third-party category as an ordinary expense", () => {
    const renamed: FinanceCategory[] = [
      ...CATEGORIES,
      { id: "owed", kind: "expense", name: "Empréstimos", fallback: false, neutral: false },
    ];
    const totals = [total("owed", "150.00")];

    expect(categoryBars(totals, renamed, "expense", "BRL")).toHaveLength(1);
    expect(owedSpending(totals, renamed, "BRL")).toBeNull();
  });

  it("names a deleted category", () => {
    const [bar] = categoryBars([total("gone", "10.00")], CATEGORIES, "expense", "BRL");

    expect(bar.label).toBe("Categoria apagada");
  });
});

describe("uncategorizedShare", () => {
  it("is the share of the spending without a category, rounded", () => {
    const bars = categoryBars(
      [total("food", "700.00"), total(null, "300.00")],
      CATEGORIES,
      "expense",
      "BRL",
    );

    expect(uncategorizedShare(bars)).toBe(30);
  });

  it("never shows 0% when there is something without a category", () => {
    const bars = categoryBars(
      [total("food", "9999.00"), total(null, "1.00")],
      CATEGORIES,
      "expense",
      "BRL",
    );

    expect(uncategorizedShare(bars)).toBe(1);
  });

  it("is null when everything has a category or nothing was spent", () => {
    const named = categoryBars([total("food", "10.00")], CATEGORIES, "expense", "BRL");
    const refund = categoryBars([total(null, "-5.00")], CATEGORIES, "expense", "BRL");

    expect(uncategorizedShare(named)).toBeNull();
    expect(uncategorizedShare([])).toBeNull();
    expect(uncategorizedShare(refund)).toBeNull();
  });
});

describe("topSpending", () => {
  it("takes the largest named categories, without the uncategorized one", () => {
    const more: FinanceCategory[] = [
      ...CATEGORIES,
      { id: "fun", kind: "expense", name: "Lazer", fallback: false, neutral: false },
      { id: "car", kind: "expense", name: "Carro", fallback: false, neutral: false },
    ];
    const bars = categoryBars(
      [
        total("food", "300.00"),
        total(null, "999.00"),
        total("home", "2000.00"),
        total("fun", "50.00"),
        total("car", "400.00"),
      ],
      more,
      "expense",
      "BRL",
    );

    expect(topSpending(bars, 3).map((b) => b.label)).toEqual(["Moradia", "Carro", "Alimentação"]);
  });

  it("leaves out categories where refunds were larger than the spending", () => {
    const bars = categoryBars([total("food", "-20.00")], CATEGORIES, "expense", "BRL");

    expect(topSpending(bars)).toEqual([]);
  });
});

describe("balanceGap", () => {
  it("is null without the bank balance or when they match", () => {
    expect(balanceGap("100.00", null)).toBeNull();
    expect(balanceGap("100.00", "100.00")).toBeNull();
    expect(balanceGap("100.00", "90.50")).toBe("9.50");
  });
});

describe("institutionLabel", () => {
  it("falls back to Outra", () => {
    expect(institutionLabel("itau")).toBe("Itaú");
    expect(institutionLabel("desconhecido")).toBe("Outra");
  });
});

describe("invoiceRemaining", () => {
  it("is what is left, never negative", () => {
    expect(invoiceRemaining("80.00", "30.00")).toBe("50.00");
    expect(invoiceRemaining("80.00", "100.00")).toBe("0.00");
  });
});

describe("moneyPositions", () => {
  const base = { archived: false, currency: "BRL" as const };
  it("adds what is in accounts apart from what the cards owe, per currency", () => {
    const positions = moneyPositions([
      { ...base, kind: "checking", balance: "1000.50" },
      { ...base, kind: "savings", balance: "200.00" },
      { ...base, kind: "credit_card", balance: "-350.25" },
      { ...base, kind: "checking", balance: "999.00", archived: true },
      { ...base, kind: "checking", balance: "10.00", currency: "USD" },
    ]);

    expect(positions).toEqual([
      {
        currency: "BRL",
        cash: "1200.50",
        cards: "-350.25",
        hasCards: true,
        cardsState: { kind: "owed", amount: "350.25" },
      },
      { currency: "USD", cash: "10.00", cards: "0.00", hasCards: false, cardsState: null },
    ]);
  });
  it("tells a card paid beyond the bill (credit) apart from one that owes", () => {
    const [credit] = moneyPositions([{ ...base, kind: "credit_card", balance: "40.00" }]);
    const [paid] = moneyPositions([{ ...base, kind: "credit_card", balance: "0.00" }]);

    expect(credit?.cardsState).toEqual({ kind: "credit", amount: "40.00" });
    expect(paid?.cardsState).toEqual({ kind: "owed", amount: "0.00" });
  });
});

describe("monthResult", () => {
  const trend: FinanceMonthFlow[] = [
    { month: "2026-10", currency: "BRL", income: "3000.00", expense: "3200.40" },
    { month: "2026-11", currency: "BRL", income: "5000.00", expense: "1234.56" },
  ];
  it("is income minus spending of the chosen month", () => {
    expect(monthResult(trend, "2026-11", "BRL")).toEqual({
      income: "5000.00",
      expense: "1234.56",
      net: "3765.44",
    });
    expect(monthResult(trend, "2026-10", "BRL")?.net).toBe("-200.40");
  });
  it("is null when the month or currency is not in the series", () => {
    expect(monthResult(trend, "2026-11", "USD")).toBeNull();
  });
});

describe("budgetText", () => {
  it("says what is left or how much it went over, in words", () => {
    expect(budgetText({ status: "ok", remaining: "50.00" })).toEqual({
      label: "Dentro",
      verb: "falta",
      amount: "50.00",
    });
    expect(budgetText({ status: "warn", remaining: "10.00" })).toEqual({
      label: "Perto do limite",
      verb: "falta",
      amount: "10.00",
    });
    expect(budgetText({ status: "over", remaining: "-25.50" })).toEqual({
      label: "Estourou",
      verb: "passou",
      amount: "25.50",
    });
    expect(budgetText({ status: "none", remaining: null })).toEqual({
      label: "Sem orçamento",
      verb: null,
      amount: null,
    });
  });
});

describe("recurrenceText", () => {
  it("names every interval the way people say it", () => {
    expect(recurrenceText({ start: "2026-12", every_months: 1, end: null })).toBe("Todo mês");
    expect(recurrenceText({ start: "2026-12", every_months: 2, end: null })).toBe("A cada 2 meses");
    expect(recurrenceText({ start: "2027-01", every_months: 12, end: null })).toBe(
      "Todo ano em janeiro",
    );
    expect(recurrenceText({ start: "2027-08", every_months: 24, end: null })).toBe(
      "A cada 2 anos, em agosto",
    );
    expect(recurrenceText({ start: "2027-02", every_months: null, end: null })).toBe(
      "Só em fevereiro de 2027",
    );
  });

  it("adds the last month when there is one", () => {
    expect(recurrenceText({ start: "2026-12", every_months: 1, end: "2027-06" })).toBe(
      "Todo mês, até junho de 2027",
    );
  });
});

describe("ruleRangeText", () => {
  it("says the value range in words, or nothing without one", () => {
    expect(ruleRangeText("100.00", "500.00", "BRL", false)).toBe(
      "de R$\u00a0100,00 a R$\u00a0500,00",
    );
    expect(ruleRangeText("100.00", null, "BRL", false)).toBe("a partir de R$\u00a0100,00");
    expect(ruleRangeText(null, "50.00", "BRL", false)).toBe("até R$\u00a050,00");
    expect(ruleRangeText(null, null, "BRL", false)).toBeNull();
  });
});

describe("filterRules", () => {
  const rules = [
    { id: "1", pattern: "UBER TRIP", category_id: "t" },
    { id: "2", pattern: "PADARIA", category_id: "f" },
  ];
  const names = new Map([
    ["t", "Transporte"],
    ["f", "Alimentação"],
  ]);

  it("finds by text or category, ignoring case and accents", () => {
    expect(filterRules(rules, "uber", names).map((r) => r.id)).toEqual(["1"]);
    expect(filterRules(rules, "alimentacao", names).map((r) => r.id)).toEqual(["2"]);
    expect(filterRules(rules, "  ", names)).toHaveLength(2);
  });
});

describe("suggestionName", () => {
  it("turns the shouting bank text into a readable name", () => {
    expect(suggestionName("NETFLIX.COM")).toBe("Netflix.com");
    expect(suggestionName("CONTA DE LUZ")).toBe("Conta de luz");
    expect(suggestionName("X".repeat(100))).toHaveLength(80);
  });
});

describe("calendarWeeks", () => {
  it("lays the month in weeks from Sunday, with the day's numbers", () => {
    // Dezembro de 2026 começa numa terça.
    const weeks = calendarWeeks("2026-12", [
      { day: "2026-12-01", income: "0.00", expense: "50.00" },
      { day: "2026-12-31", income: "10.00", expense: "0.00" },
    ]);

    expect(weeks).toHaveLength(5);
    expect(weeks[0].slice(0, 3).map((c) => c?.day ?? null)).toEqual([null, null, 1]);
    expect(weeks[0][2]?.expense).toBe("50.00");
    expect(weeks[0][3]?.expense).toBe("0.00");
    expect(weeks[4].map((c) => c?.day ?? null)).toEqual([27, 28, 29, 30, 31, null, null]);
    expect(weeks[4][4]?.income).toBe("10.00");
  });
});

describe("batchFileSummary", () => {
  const row = (posted_on: string, amount: string, duplicate = false) => ({
    posted_on,
    amount,
    duplicate,
  });

  it("counts only the new rows and finds the period of the whole file", () => {
    expect(
      batchFileSummary([
        row("2026-11-20", "-10.10"),
        row("2026-11-02", "100.00"),
        row("2026-11-30", "-5.00", true),
      ]),
    ).toEqual({
      fresh: 2,
      duplicates: 1,
      recurring: 0,
      income: "100.00",
      expense: "10.10",
      first: "2026-11-02",
      last: "2026-11-30",
    });
  });

  it("has no period without rows", () => {
    expect(batchFileSummary([])).toMatchObject({ fresh: 0, first: null, last: null });
  });

  describe("lines that look like an entry a recurring model already posted", () => {
    const rent = { description: "Aluguel", posted_on: "2026-11-05" };
    const rows = [
      { ...row("2026-11-05", "-1500.00"), recurring: rent },
      row("2026-11-07", "-20.00"),
      { ...row("2026-11-08", "-30.00", true), recurring: null },
    ];

    it("leaves them out of the new ones and of the totals by default", () => {
      expect(batchFileSummary(rows)).toMatchObject({
        fresh: 1,
        duplicates: 1,
        recurring: 1,
        income: "0.00",
        expense: "20.00",
      });
    });

    it("counts them as new when the person asks to import anyway", () => {
      expect(batchFileSummary(rows, false)).toMatchObject({
        fresh: 2,
        duplicates: 1,
        recurring: 1,
        expense: "1520.00",
      });
    });

    it("does not count a repeated line as recurring", () => {
      const repeated = [{ ...row("2026-11-05", "-1500.00", true), recurring: rent }];
      expect(batchFileSummary(repeated)).toMatchObject({ fresh: 0, duplicates: 1, recurring: 0 });
    });
  });
});

describe("rowStatus", () => {
  const rent = { description: "Aluguel", posted_on: "2026-11-05" };

  it("tells a repeated line, a line left out and a new line apart", () => {
    expect(rowStatus({ duplicate: true }, true)).toBe("já existe");
    expect(rowStatus({ duplicate: false, recurring: rent }, true)).toBe("fica de fora");
    expect(rowStatus({ duplicate: false, recurring: rent }, false)).toBe("nova");
    expect(rowStatus({ duplicate: false, recurring: null }, true)).toBe("nova");
  });
});

describe("recurringSkippedText", () => {
  it("agrees with the number and says how to bring the lines back", () => {
    expect(recurringSkippedText(1)).toBe(
      "1 linha ficou de fora por já ter sido lançada por um recorrente. Para importar essa linha mesmo assim, desfaça a importação em Extratos importados e importe de novo sem deixar de fora.",
    );
    expect(recurringSkippedText(3)).toContain(
      "3 linhas ficaram de fora por já terem sido lançadas",
    );
    expect(recurringSkippedText(3)).toContain("por recorrentes");
  });
});

describe("firstSteps", () => {
  it("marks what is done and points at the next step", () => {
    const steps = firstSteps({ entries: 3, categorized: false, budgets: false, forecasts: true });

    expect(steps.map((s) => [s.id, s.done])).toEqual([
      ["account", true],
      ["entries", true],
      ["categorize", false],
      ["budget", false],
      ["forecast", true],
    ]);
    expect(steps.find((s) => !s.done)?.tab).toBe("transactions");
  });
});

describe("tabFromQuery", () => {
  it("opens the tab named in the address, or the summary", () => {
    expect(tabFromQuery("importar")).toBe("import");
    expect(tabFromQuery("lancamentos")).toBe("transactions");
    expect(tabFromQuery("qualquer")).toBe("summary");
    expect(tabFromQuery(null)).toBe("summary");
  });
});

describe("nextDueDate", () => {
  it("is this month while the day has not passed, else the next one", () => {
    expect(nextDueDate("2026-12-04", 10)).toBe("2026-12-10");
    expect(nextDueDate("2026-12-10", 10)).toBe("2026-12-10");
    expect(nextDueDate("2026-12-11", 10)).toBe("2027-01-10");
  });

  it("falls on the last day of a shorter month", () => {
    expect(nextDueDate("2027-02-01", 31)).toBe("2027-02-28");
  });
});

describe("latestMonth", () => {
  it("is the month of the newest new row, or null without any", () => {
    expect(
      latestMonth([
        { posted_on: "2026-10-30", duplicate: false },
        { posted_on: "2026-11-02", duplicate: false },
        { posted_on: "2026-12-01", duplicate: true },
      ]),
    ).toBe("2026-11");
    expect(latestMonth([{ posted_on: "2026-12-01", duplicate: true }])).toBeNull();
  });
});

describe("forecastMonthStatus", () => {
  const item = (amount: string, realized: string | null, covered_by: string | null = null) => ({
    amount,
    realized,
    covered_by,
  });

  it("separa o realizado, o coberto por recorrente e o que segue em aberto", () => {
    const status = forecastMonthStatus([
      item("120.00", "131.50"),
      item("1450.00", null, "Aluguel"),
      item("800.00", null),
      item("90.10", null),
    ]);

    expect(status).toEqual({
      total: 4,
      realized: 1,
      covered: 1,
      open: 2,
      openAmount: "890.10",
    });
  });

  it("o realizado vale mais que a cobertura: não conta duas vezes", () => {
    const status = forecastMonthStatus([item("1450.00", "1500.00", "Aluguel")]);

    expect([status.realized, status.covered, status.open]).toEqual([1, 0, 0]);
  });

  it("sem previsões, tudo zerado", () => {
    expect(forecastMonthStatus([])).toEqual({
      total: 0,
      realized: 0,
      covered: 0,
      open: 0,
      openAmount: "0.00",
    });
  });
});

describe("budgetComparison", () => {
  it("compara o orçamento só com o previsto das categorias que têm orçamento", () => {
    // R$ 2.000 de orçamento (Moradia); o previsto de Moradia é 1.800, mesmo que o mês
    // tenha mais 3.000 em categorias sem orçamento.
    expect(budgetComparison({ budget: "2000.00", budgeted: "1800.00" })).toEqual({
      hasBudget: true,
      room: "200.00",
      over: false,
    });
  });

  it("passa do orçamento quando o previsto das categorias com orçamento é maior", () => {
    expect(budgetComparison({ budget: "2000.00", budgeted: "2000.01" })).toEqual({
      hasBudget: true,
      room: "-0.01",
      over: true,
    });
  });

  it("no limite exato não passa, e sem orçamento não há comparação", () => {
    expect(budgetComparison({ budget: "500.00", budgeted: "500.00" }).over).toBe(false);
    expect(budgetComparison({ budget: "0.00", budgeted: "800.00" })).toMatchObject({
      hasBudget: false,
      over: false,
    });
  });
});

describe("budgetSplit", () => {
  it("separa o previsto no que tem orçamento e no resto", () => {
    expect(budgetSplit({ total: "4800.00", budgeted: "1800.00" })).toEqual({
      inside: "1800.00",
      outside: "3000.00",
    });
    expect(budgetSplit({ total: "1800.00", budgeted: "1800.00" }).outside).toBe("0.00");
  });

  it("nunca deixa o resto negativo, mesmo com números inconsistentes", () => {
    expect(budgetSplit({ total: "100.00", budgeted: "100.01" }).outside).toBe("0.00");
  });
});

describe("projectionMonthTotals", () => {
  it("soma previsto, recorrentes e parcelas; o gráfico junta previsto e recorrentes", () => {
    expect(
      projectionMonthTotals({ forecast: "800.00", installments: "300.50", recurring: "1500.00" }),
    ).toEqual({ planned: "2300.00", total: "2600.50" });
  });
});
