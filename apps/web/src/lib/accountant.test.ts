import { describe, expect, it } from "vitest";

import { accountantReport } from "./accountant";
import type { ForeignTax, Irpf, MonthlyTax } from "./api";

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
  pending: [
    {
      name: "CDB Exemplo",
      asset_class: "renda_fixa",
      currency: "BRL",
      code_hint: "04.02",
      reason: "Valor aplicado.",
      quantity: null,
      cost: null,
      invested_before: "1000.00",
      invested: "727.27",
      receivable: null,
    },
    {
      name: "ITSA4",
      asset_class: "acoes",
      currency: "BRL",
      code_hint: null,
      reason: "JCP a receber.",
      quantity: null,
      cost: null,
      invested_before: null,
      invested: null,
      receivable: "15.00",
    },
    {
      name: "VOO",
      asset_class: "etf_exterior",
      currency: "USD",
      code_hint: null,
      reason: "Na aba Exterior.",
      quantity: "2",
      cost: "800.00",
      invested_before: null,
      invested: null,
      receivable: null,
    },
  ],
  income: {
    dividends: group([{ ticker: "AAAA3", amount: "42.10" }], "42.10"),
    fii_income: group([], "0.00"),
    jcp: group([], "0.00"),
    bonus: group([], "0.00"),
    exempt_stock_gains: {
      sheet: null,
      code: null,
      label: null,
      amount: "0.00",
      uncertain: false,
    },
  },
  other_income: [],
  cost_gaps: [],
  losses_end: { comum: "300.00", fii: "0.00", day_trade: "0.00" },
  doubtful_losses: ["comum"],
  withholding_left_end: "1.27",
  lending: null,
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
  const html = accountantReport({ irpf, monthly, foreign: null, generatedOn: "2026-02-01" });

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

  it("pendentes levam o valor de 31/12 dos dois anos e o código provável", () => {
    const pending = html.slice(
      html.indexOf("Pendentes de conferência"),
      html.indexOf("<h2>Rendimentos"),
    );
    expect(pending).toContain("31/12/2024");
    expect(pending).toContain("1.000,00");
    expect(pending).toContain("727,27");
    expect(pending).toContain("04.02");
    expect(pending).toContain("15,00");
    expect(pending).toMatch(/US\$\s800,00/);
    expect(pending).toContain("conferir");
  });

  it("avisa o contador quando falta o custo de uma venda", () => {
    expect(html).not.toContain("custo incompleto");
    const doubtful = accountantReport({
      irpf: {
        ...irpf,
        cost_gaps: [{ ticker: "AAAA3", trade_date: "2025-03-10", kind: "shortfall" }],
        income: {
          ...irpf.income,
          exempt_stock_gains: { ...irpf.income.exempt_stock_gains, uncertain: true },
        },
        pending: irpf.pending.map((p) => ({ ...p, cost_pending: p.name === "VOO" })),
      },
      monthly: {
        ...monthly,
        months: monthly.months.map((m) => ({ ...m, uncertain: m.month === "2025-03" })),
      },
      foreign: null,
      generatedOn: "2026-02-01",
    });

    const [before] = doubtful.split("<h2>Bens e Direitos");
    expect(before).toContain("Vendas com o custo incompleto");
    expect(before).toContain("AAAA3");
    expect(before).toContain("10/03/2025");
    expect(doubtful).toContain("03/2025 (a conferir)");
    expect(doubtful).toMatch(/Ganhos isentos com ações: R\$\s0,00 \(a conferir\)/);
    expect(doubtful).toContain("Na aba Exterior. (custo incompleto: conferir)");
  });

  it("texto da pessoa nunca vira marcação", () => {
    expect(html).not.toContain("<script");
    expect(html).toContain("&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt; &amp; cia");
  });

  it("não carrega nada de fora", () => {
    expect(html).toContain("default-src 'none'");
    expect(html).not.toMatch(/(src|href)=/);
  });

  it("leva o prejuízo, o IRRF que sobrou, o aluguel e o exterior", () => {
    const foreign = {
      year: 2025,
      unavailable: null,
      holdings: [
        {
          ticker: "VOO",
          group: "03",
          code: "01",
          cost_before_brl: "0.00",
          cost_brl: "2750.00",
          description: "2 cotas <b>",
          cost_pending: true,
        },
      ],
      totals: {
        result_brl: "800.00",
        loss_before: "0.00",
        base: "800.00",
        credit: "20.00",
        tax_due: "100.00",
        loss_after: "0.00",
      },
      skipped: [],
    } as unknown as ForeignTax;
    const lending = { gross: "10.00", withheld: "2.25", net: "7.75", reason: "Exclusiva." };
    const full = accountantReport({
      irpf: { ...irpf, lending: { ...lending, settlements: 1 } },
      monthly,
      foreign,
      generatedOn: "2026-02-01",
    });

    expect(html).toContain("ações, ETF e BDR (a conferir)");
    expect(html).toContain("300,00");
    expect(html).toContain("1,27");
    expect(html).not.toContain("<h2>Exterior");
    expect(html).not.toContain("Aluguel de ações");
    expect(full).toContain("7,75");
    expect(full).toContain("03.01");
    expect(full).toContain("2.750,00");
    expect(full).toContain("2 cotas &lt;b&gt; (custo incompleto: conferir)");
    expect(full).toContain("100,00");
  });
});
