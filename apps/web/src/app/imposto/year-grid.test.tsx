import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { TaxMonth } from "@/lib/api";

import { YearGrid } from "./year-grid";

const POOL = { result: "0.00", exempt_gain: "0.00", taxable: "0.00", tax: "0.00" };
const MONTH = {
  month: "2026-03",
  stock_sales: "25000.00",
  stock_exemption_limit: "20000.00",
  pools: [
    { ...POOL, pool: "comum", result: "600.00", taxable: "600.00", tax: "90.00" },
    { ...POOL, pool: "fii" },
  ],
  darf: "90.00",
  carried_out: "0.00",
  due_date: "2026-04-30",
  status: "due",
  payment: null,
} as unknown as TaxMonth;
const render = (month: Partial<TaxMonth> = {}, hidden = false) =>
  renderToStaticMarkup(
    <YearGrid months={[{ ...MONTH, ...month }]} year={2026} today="2026-04-10" hidden={hidden} />,
  );

describe("YearGrid", () => {
  it("traz os 12 meses, com o que já passou sem venda e o que ainda vem", () => {
    const html = render();
    expect(html.match(/<li/g)).toHaveLength(12);
    expect(html.match(/Sem venda/g)).toHaveLength(3);
    expect(html.match(/Ainda não/g)).toHaveLength(8);
  });
  it("mostra base e imposto só do tipo que teve resultado, a situação e o limite", () => {
    const html = render();
    expect(html).toContain("600,00");
    expect(html).toContain("90,00");
    expect(html).not.toContain(">FII<");
    expect(html).toContain("A pagar");
    expect(html).toContain("30/04/2026");
    expect(html).toContain("Passou do limite de isenção");
  });
  it("pago mostra a data do pagamento", () => {
    const payment = { paid_on: "2026-04-15" } as TaxMonth["payment"];
    const html = render({ status: "paid", payment });
    expect(html).toContain("✓ Pago");
    expect(html).toContain("15/04/2026");
  });
  it("com os valores ocultos, nem valor, situação ou limite", () => {
    const html = render({}, true);
    for (const text of ["600,00", "A pagar", "Passou do limite", "Vence em"])
      expect(html).not.toContain(text);
  });
});
