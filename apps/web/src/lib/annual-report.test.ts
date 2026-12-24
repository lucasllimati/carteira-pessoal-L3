import { describe, expect, it } from "vitest";

import { annualReport, reportYears } from "./annual-report";

const point = (date: string, market: string, invested: string, contributed: string) => ({
  date,
  market_value: market,
  invested,
  contributed,
});

const base = {
  year: 2025,
  today: "2026-12-12",
  points: [
    point("2024-12-30", "10000.00", "9000.00", "9000.00"),
    point("2025-06-30", "12000.00", "11000.00", "11000.00"),
    point("2025-12-30", "13500.00", "11500.00", "11500.00"),
    point("2026-01-02", "13600.00", "11500.00", "11500.00"),
  ],
  history: [
    { month: "2025-03", currency: "BRL", bought: "2500.00", sold: "0.00" },
    { month: "2025-09", currency: "BRL", bought: "0.00", sold: "100.00" },
    { month: "2025-09", currency: "USD", bought: "50.00", sold: "0.00" },
    { month: "2026-02", currency: "BRL", bought: "999.00", sold: "0.00" },
  ],
  income: [
    { pay_date: "2025-02-14", ticker: "MXRF11", amount: "10.00", currency: "BRL" },
    { pay_date: "2025-03-14", ticker: "MXRF11", amount: "11.00", currency: "BRL" },
    { pay_date: "2025-05-20", ticker: "ITSA4", amount: "30.00", currency: "BRL" },
    { pay_date: "2026-01-14", ticker: "MXRF11", amount: "12.00", currency: "BRL" },
  ],
  tax: [
    { month: "2025-04", darf: "45.00", payment: { total: "45.00" }, uncertain: false },
    { month: "2025-08", darf: "0.00", payment: null },
    { month: "2025-10", darf: "20.00", payment: null },
  ],
  returns: [{ year: 2025, portfolio: "8.10", cdi: "13.36", gain: "1000.00", income: "51.00" }],
};

describe("annualReport", () => {
  it("liga o início, o dinheiro novo e a valorização ao fim do ano", () => {
    const report = annualReport(base);

    expect(report.start).toEqual({ date: "2024-12-30", market: "10000.00", invested: "9000.00" });
    expect(report.end).toEqual({ date: "2025-12-30", market: "13500.00", invested: "11500.00" });
    expect(report.newMoney).toBe("2500.00");
    expect(report.result).toBe("1000.00");
    // O ganho soma os proventos que caíram em dinheiro: não ficam no valor de mercado.
    expect(report.gain).toBe("1051.00");
    expect(report.partial).toBe(false);
  });

  it("soma compras, vendas, proventos e DARF só do ano e em reais", () => {
    const report = annualReport(base);

    expect([report.bought, report.sold]).toEqual(["2500.00", "100.00"]);
    expect(report.income).toBe("51.00");
    expect(report.incomeByTicker).toEqual([
      { ticker: "ITSA4", amount: "30.00" },
      { ticker: "MXRF11", amount: "21.00" },
    ]);
    expect([report.darf, report.darfPaid, report.darfMonths]).toEqual(["65.00", "45.00", 2]);
    expect(report.returns).toEqual({ pct: "8.10", cdi: "13.36" });
  });

  it("diz quando o DARF do ano pode mudar", () => {
    const [april, ...others] = base.tax;

    expect(annualReport(base).darfUncertain).toBe(false);
    expect(
      annualReport({ ...base, tax: [{ ...april, uncertain: true }, ...others] }).darfUncertain,
    ).toBe(true);
    // De outro ano, não conta.
    const other = { month: "2026-01", darf: "10.00", payment: null, uncertain: true };
    expect(annualReport({ ...base, tax: [...base.tax, other] }).darfUncertain).toBe(false);
  });

  it("o ano em curso vai até hoje e não conta provento futuro", () => {
    const report = annualReport({
      ...base,
      year: 2026,
      today: "2026-01-10",
      income: [
        ...base.income,
        { pay_date: "2026-01-20", ticker: "ITSA4", amount: "5.00", currency: "BRL" },
      ],
    });

    expect(report.partial).toBe(true);
    expect(report.end?.date).toBe("2026-01-02");
    expect(report.income).toBe("0.00");
  });

  it("o primeiro ano começa do zero", () => {
    const report = annualReport({ ...base, year: 2024, returns: [] });

    expect(report.start).toBeNull();
    expect(report.newMoney).toBe("9000.00");
    expect(report.result).toBe("1000.00");
    expect(report.returns).toBeNull();
  });

  it("ano sem série de valor fica sem a ponte", () => {
    const report = annualReport({ ...base, year: 2023 });

    expect([report.end, report.newMoney, report.result, report.gain]).toEqual([
      null,
      null,
      null,
      null,
    ]);
  });
});

describe("reportYears", () => {
  it("anos com movimento e o ano de hoje, do mais recente", () => {
    expect(reportYears(base.history, "2026-12-12")).toEqual([2026, 2025]);
  });
});
