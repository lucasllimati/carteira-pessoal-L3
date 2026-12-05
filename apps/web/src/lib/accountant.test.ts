import { describe, expect, it } from "vitest";

import { accountantReport } from "./accountant";
import type { Irpf, MonthlyTax } from "./api";

const group = (items: { ticker: string; amount: string }[], total: string) => ({
  sheet: "isentos",
  code: "09",
  label: "Lucros e dividendos",
  items,
  total,
});

const irpf = {
  disclaimer: "Confira com um contador.",
  year: 2025,
  assets: [
    {
      ticker: "AAAA3",
      code: "03.01",
      quantity: "100",
      cost_before: "0.00",
      cost: "1500.00",
      description: '100 ações <script>alert("x")</script> & cia',
      cost_pending: false,
    },
  ],
  pending: [],
  income: {
    dividends: group([{ ticker: "AAAA3", amount: "42.10" }], "42.10"),
    fii_income: group([], "0.00"),
    jcp: group([], "0.00"),
    bonus: group([], "0.00"),
    exempt_stock_gains: { sheet: null, code: null, label: null, amount: "0.00" },
  },
  other_income: [],
} as unknown as Irpf;

const monthly = {
  months: [
    {
      month: "2025-03",
      darf: "150.00",
      due_date: "2025-04-30",
      payment: { paid_on: "2025-04-20", total: "150.00" },
    },
    { month: "2024-12", darf: "99.00", due_date: "2025-01-31", payment: null },
    { month: "2025-05", darf: "0.00", due_date: null, payment: null },
  ],
} as unknown as MonthlyTax;

describe("accountantReport", () => {
  const html = accountantReport({ irpf, monthly, generatedOn: "2026-02-01" });

  it("reúne bens, rendimentos e os DARFs do ano", () => {
    expect(html).toContain("Ano-calendário 2025");
    expect(html).toContain("AAAA3");
    expect(html).toContain("1.500,00");
    expect(html).toContain("42,10");
    expect(html).toContain("Rendimentos Isentos e Não Tributáveis, código 09");
    expect(html).toContain("03/2025");
    expect(html).toContain("20/04/2025");
    expect(html).not.toContain("99,00");
  });

  it("texto da pessoa nunca vira marcação", () => {
    expect(html).not.toContain("<script");
    expect(html).toContain("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; cia");
  });

  it("não carrega nada de fora", () => {
    expect(html).toContain("default-src 'none'");
    expect(html).not.toMatch(/(src|href)=/);
  });
});
