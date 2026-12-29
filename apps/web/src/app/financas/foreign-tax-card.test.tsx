import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { FinanceTransaction, PurchaseTax } from "@/lib/api";

import { ForeignTaxes } from "./foreign-tax-card";

const entry = (id: string, description: string, amount: string) =>
  ({
    id,
    description,
    title: null,
    posted_on: "2026-11-10",
    amount,
    currency: "BRL",
  }) as unknown as FinanceTransaction;
const item: PurchaseTax = {
  tax: entry("a", "IOF COMPRA INTERNACIONAL", "-3.50"),
  purchase: entry("b", "LOJA QA", "-100.00"),
};
const html = (items: PurchaseTax[], hidden = false) =>
  renderToStaticMarkup(
    <ForeignTaxes items={items} hidden={hidden} busy={false} onAnswer={() => {}} />,
  );

describe("IOF de compra no exterior", () => {
  it("mostra a compra, o IOF e o total", () => {
    const text = html([item]);
    for (const part of ["100,00", "3,50", "103,50", "Pôr junto", "Não é desta"]) {
      expect(text).toContain(part);
    }
    expect(text).not.toContain("-R$");
  });

  it("some quando não há, e esconde os valores", () => {
    expect(html([])).toBe("");
    expect(html([item], true)).not.toMatch(/\d,\d\d/);
  });
});
