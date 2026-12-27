import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { RedeemOrder } from "@/lib/api";

import { RedeemList } from "./redeem-card";

const order: RedeemOrder = {
  items: [
    {
      id: "1",
      name: "LCI",
      is_emergency_reserve: false,
      maturity_date: null,
      source: "curve",
      total: { gross: "1100.00", iof: "0.00", income_tax: "0.00", net: "1100.00" },
      tax_pct: "0.00",
      next_drop: null,
      take: { gross: "1100.00", iof: "0.00", income_tax: "0.00", net: "1100.00" },
    },
    {
      id: "2",
      name: "CDB novo",
      is_emergency_reserve: false,
      maturity_date: "2028-01-03",
      source: "balance",
      total: { gross: "1100.00", iof: "0.00", income_tax: "22.50", net: "1077.50" },
      tax_pct: "2.05",
      next_drop: { day: "2027-03-12", saving: "2.50" },
      take: null,
    },
  ],
  unknown: [{ id: "3", name: "CDB sem regra", reason: "tax" }],
  missing: "400.00",
};
const html = (asked: boolean, hidden = false) =>
  renderToStaticMarkup(<RedeemList order={order} asked={asked} hidden={hidden} />);

describe("RedeemList", () => {
  it("numera a fila, diz quanto tirar e quando o imposto cai", () => {
    const text = html(true);
    expect(text).toContain("1. LCI");
    expect(text).toContain("sem imposto hoje");
    expect(text).toContain("imposto de 2,05% do valor");
    expect(text).toMatch(/Esperando até 12\/03\/2027, o imposto cai .*2,50/);
    expect(text).toMatch(/ainda faltam .*400,00/);
    expect(text).toContain("CDB sem regra");
  });

  it("sem valor pedido, não fala em faltar", () => {
    expect(html(false)).not.toContain("ainda faltam");
  });

  it("respeita valores escondidos", () => {
    expect(html(true, true)).not.toContain("1.100,00");
  });
});
