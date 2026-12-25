import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";

import type { MonthlyTax, TaxMonth } from "@/lib/api";

import { MonthlyTaxPanel } from "./monthly-tax";

const POOL = {
  result: "600.00",
  exempt_gain: "0.00",
  loss_before: "0.00",
  loss_used: "0.00",
  loss_after: "0.00",
  taxable: "600.00",
};
const MONTH: TaxMonth = {
  month: "2026-03",
  stock_sales: "0.00",
  stock_exemption_limit: "20000.00",
  stock_exempt: true,
  pools: [
    { ...POOL, pool: "comum", rate_pct: "15", tax: "0.00", result: "0.00", taxable: "0.00" },
    { ...POOL, pool: "fii", rate_pct: "20", tax: "120.00" },
  ],
  tax_due: "120.00",
  withholding: "0.00",
  withholding_noted: "0.00",
  withholding_day_trade: "0.00",
  withholding_source: "estimated",
  withholding_used: "0.00",
  withholding_left: "0.00",
  carried_in: "0.00",
  darf: "120.00",
  carried_out: "0.00",
  darf_code: "6015",
  due_date: "2026-04-30",
  estimated: false,
  cost_pending: false,
  uncertain: false,
  doubtful_losses: [],
  units_exempt: false,
  day_trade: false,
  sales: [],
  status: "due",
  payment: null,
};
const DATA: MonthlyTax = {
  disclaimer: "",
  stock_exemption_limit_now: "20000.00",
  sources: [],
  opening_losses: { comum: "0.00", fii: "0.00" },
  months: [MONTH],
  outside: [],
  today: "2026-04-10",
  payments_outside: [],
  cost_gaps: [],
};
const html = (data: Partial<MonthlyTax> = {}) =>
  renderToStaticMarkup(
    <MonthlyTaxPanel data={{ ...DATA, ...data }} hidden={false} onChanged={vi.fn()} />,
  );
const darfCard = (page: string) => {
  const from = page.indexOf('id="darf"');
  return page.slice(from, page.indexOf("</section>", from));
};

describe("imposto do mês com o custo incompleto", () => {
  it("avisa no topo e ao lado do valor que a pessoa copia e paga", () => {
    const page = html({
      months: [{ ...MONTH, cost_pending: true, uncertain: true }],
      cost_gaps: [{ ticker: "HGLG11", trade_date: "2026-03-10", kind: "shortfall" }],
    });

    expect(page).toContain("Falta o custo de 1 venda");
    expect(darfCard(page)).toContain("a conferir");
    expect(darfCard(page)).toContain("Corrija antes de pagar");
  });

  it("o mês que só herda o prejuízo diz de onde vem a dúvida", () => {
    const page = html({ months: [{ ...MONTH, uncertain: true }] });

    expect(darfCard(page)).toContain("de outro mês");
  });

  it("sem dúvida, nada muda", () => {
    expect(html()).not.toContain("a conferir");
    expect(html()).not.toContain("Falta o custo");
  });

  it("marca só o prejuízo do grupo que pode mudar", () => {
    const month = { ...MONTH, uncertain: false, doubtful_losses: ["fii" as const] };
    const [, losses] = html({ months: [month] }).split("Prejuízo a compensar hoje");

    expect(losses.match(/a conferir/g)).toHaveLength(1);
    expect(losses.indexOf("a conferir")).toBeGreaterThan(losses.indexOf("FII"));
  });

  it("a venda fora da apuração mensal também diz que falta o custo", () => {
    const outside = {
      trade_date: "2026-03-10",
      ticker: "VOO",
      asset_class: "etfs_exterior" as const,
      currency: "USD" as const,
      profit: "160.00",
      reason: "Exterior.",
      day_trade: false,
    };

    expect(html({ outside: [{ ...outside, cost_pending: true }] })).toContain("custo a informar");
    expect(html({ outside: [{ ...outside, cost_pending: false }] })).not.toContain(
      "custo a informar",
    );
  });
});
