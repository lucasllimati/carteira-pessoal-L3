import { describe, expect, it } from "vitest";

import type { TaxMonth } from "./api";
import {
  carriedLosses,
  darfsByStatus,
  monthKey,
  monthTitle,
  taxYears,
  thermometer,
  yearSummary,
} from "./tax";

function month(key: string, extra: Partial<TaxMonth> = {}): TaxMonth {
  return {
    month: key,
    stock_sales: "0.00",
    stock_exemption_limit: "20000.00",
    stock_exempt: true,
    pools: [
      {
        pool: "comum",
        result: "0.00",
        exempt_gain: "0.00",
        loss_before: "0.00",
        loss_used: "0.00",
        loss_after: "0.00",
        taxable: "0.00",
        rate_pct: "15",
        tax: "0.00",
      },
      {
        pool: "fii",
        result: "0.00",
        exempt_gain: "0.00",
        loss_before: "0.00",
        loss_used: "0.00",
        loss_after: "0.00",
        taxable: "0.00",
        rate_pct: "20",
        tax: "0.00",
      },
    ],
    tax_due: "0.00",
    withholding: "0.00",
    withholding_noted: "0.00",
    withholding_day_trade: "0.00",
    withholding_source: "estimated",
    withholding_used: "0.00",
    withholding_left: "0.00",
    carried_in: "0.00",
    darf: "0.00",
    carried_out: "0.00",
    darf_code: "6015",
    due_date: null,
    estimated: false,
    cost_pending: false,
    uncertain: false,
    doubtful_losses: [],
    units_exempt: false,
    day_trade: false,
    sales: [],
    ...extra,
  };
}

describe("monthTitle", () => {
  it("só a primeira letra maiúscula", () => {
    expect(monthTitle("2025-05")).toBe("Maio de 2025");
  });
});

describe("monthKey", () => {
  it("usa a data local", () => {
    expect(monthKey(new Date(2026, 10, 30, 23, 50))).toBe("2026-11");
  });
});

describe("thermometer", () => {
  it("mostra o quanto ainda cabe no limite do mês", () => {
    const result = thermometer(
      [month("2026-11", { stock_sales: "12500.00" })],
      "2026-11",
      "20000.00",
    );

    expect(result).toEqual({
      sales: "12500.00",
      limit: "20000.00",
      remaining: "7500.00",
      exceeded: false,
      percent: 62.5,
    });
  });

  it("sem vendas no mês, nada usado do limite vigente", () => {
    expect(
      thermometer([month("2026-10", { stock_sales: "30000.00" })], "2026-11", "20000.00"),
    ).toMatchObject({ sales: "0.00", remaining: "20000.00", exceeded: false, percent: 0 });
  });

  it("acima do limite, sem sobra", () => {
    expect(
      thermometer(
        [month("2026-11", { stock_sales: "25000.00", stock_exempt: false })],
        "2026-11",
        "20000.00",
      ),
    ).toMatchObject({ remaining: "0.00", exceeded: true, percent: 100 });
  });
});

describe("darfsByStatus", () => {
  it("separa os que vencem a partir de hoje dos que já venceram", () => {
    const months = [
      month("2026-08", { darf: "120.00", due_date: "2026-09-30" }),
      month("2026-09", { darf: "0.00", carried_out: "6.45" }),
      month("2026-10", { darf: "450.00", due_date: "2026-11-30" }),
    ];

    const { upcoming, past } = darfsByStatus(months, "2026-11-20");

    expect(upcoming.map((m) => m.month)).toEqual(["2026-10"]);
    expect(past.map((m) => m.month)).toEqual(["2026-08"]);
  });

  it("usa a situação da API (fuso de São Paulo) quando ela vem", () => {
    // No navegador já é 01/12, mas para a API (São Paulo) ainda é 30/11: vence hoje.
    const months = [month("2026-10", { darf: "450.00", due_date: "2026-11-30", status: "due" })];

    const { upcoming, past } = darfsByStatus(months, "2026-12-01");

    expect(upcoming.map((m) => m.month)).toEqual(["2026-10"]);
    expect(past).toEqual([]);
  });

  it("o DARF marcado como pago (mesmo a menor) sai das duas listas", () => {
    const payment = {
      paid_on: "2026-09-25",
      principal: "120.00",
      fine: "0.00",
      interest: "0.00",
      total: "120.00",
    };
    const months = [
      month("2026-08", { darf: "120.00", due_date: "2026-09-30", status: "paid", payment }),
      month("2026-09", {
        darf: "80.00",
        due_date: "2026-10-30",
        status: "paid_partial",
        payment: { ...payment, principal: "50.00", total: "50.00" },
      }),
      month("2026-10", { darf: "450.00", due_date: "2026-11-30", status: "due" }),
    ];

    const { upcoming, past } = darfsByStatus(months, "2026-11-20");

    expect(upcoming.map((m) => m.month)).toEqual(["2026-10"]);
    expect(past).toEqual([]);
  });
});

describe("carriedLosses", () => {
  it("é o prejuízo depois do último mês com venda", () => {
    const months = [
      month("2026-03", {
        pools: month("x").pools.map((p) => (p.pool === "fii" ? { ...p, loss_after: "100.00" } : p)),
      }),
    ];

    expect(carriedLosses(months, { comum: "50.00", fii: "0.00" })).toEqual({
      comum: "0.00",
      fii: "100.00",
      day_trade: "0.00",
    });
  });

  it("sem venda, vale o prejuízo informado", () => {
    expect(carriedLosses([], { comum: "50.00", fii: "0.00" })).toEqual({
      comum: "50.00",
      fii: "0.00",
    });
  });
});

describe("taxYears e yearSummary", () => {
  const months = [
    month("2025-12", { darf: "10.00", tax_due: "11.00", stock_sales: "1000.00" }),
    month("2026-02", {
      darf: "898.20",
      tax_due: "900.00",
      withholding: "1.80",
      stock_sales: "36000.00",
    }),
    month("2026-05", {
      stock_sales: "15000.00",
      pools: month("x").pools.map((p) =>
        p.pool === "comum" ? { ...p, exempt_gain: "3000.00" } : p,
      ),
    }),
  ];

  it("lista os anos do mais novo para o mais antigo", () => {
    expect(taxYears(months)).toEqual([2026, 2025]);
  });

  it("soma o ano", () => {
    expect(yearSummary(months, 2026)).toEqual({
      stockSales: "51000.00",
      exemptGain: "3000.00",
      taxDue: "900.00",
      withholding: "1.80",
      darf: "898.20",
      months: 2,
    });
  });
});
