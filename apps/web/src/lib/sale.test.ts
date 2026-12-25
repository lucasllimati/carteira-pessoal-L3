import { describe, expect, it } from "vitest";

import type { SaleSimulation, SaleSimulationTax } from "./api";
import { saleInput, saleTaxNotes, weightAfterSale } from "./sale";

const ASSET = { ticker: "ITSA4", currency: "BRL" as const, quantity: "100" };
const TAX: SaleSimulationTax = {
  month: "2026-12",
  extra_tax: "0.00",
  net_after_tax: "1200.00",
  loss_changes: [],
  is_stock: true,
  stock_sales_before: "0.00",
  stock_sales_after: "1200.00",
  stock_exemption_limit: "20000.00",
  stock_exempt: true,
  loses_exemption: false,
  exempt: true,
  unit_exempt: false,
  estimated: false,
  uncertain: false,
  partial: false,
  darf: "0.00",
  carried_out: "0.00",
  due_date: null,
};

function sale(tax: Partial<SaleSimulationTax> | null, rest: Partial<SaleSimulation> = {}) {
  return {
    ticker: "ITSA4",
    currency: "BRL",
    trade_date: "2026-12-15",
    quantity: "100",
    quantity_left: "0",
    gross: "1200.00",
    proceeds: "1200.00",
    cost_basis: "1000.00",
    profit: "200.00",
    day_trade: false,
    cost_pending: false,
    tax: tax && { ...TAX, ...tax },
    tax_note: null,
    disclaimer: "",
    ...rest,
  } satisfies SaleSimulation;
}

const notes = (value: SaleSimulation) => saleTaxNotes(value).join(" ").replaceAll("\u00a0", " ");

describe("saleInput", () => {
  it("reads the fields in the Brazilian format", () => {
    expect(saleInput({ quantity: "10,5", price: "R$ 12,30", fees: "" }, ASSET)).toEqual({
      ticker: "ITSA4",
      currency: "BRL",
      quantity: "10.5",
      unit_price: "12.30",
      fees: "0",
    });
  });

  it.each([
    [{ quantity: "0", price: "1", fees: "" }, /quantidade maior que zero/],
    [{ quantity: "100,0000000001", price: "1", fees: "" }, /Você tem 100 de ITSA4/],
    [{ quantity: "1", price: "0,00", fees: "" }, /preço/],
    [{ quantity: "1", price: "1", fees: "x" }, /Custos/],
  ])("explains what to fix in %o", (fields, message) => {
    expect(saleInput(fields, ASSET)).toMatch(message);
  });
});

describe("weightAfterSale", () => {
  const position = { quantity: "100", market_value: "4000.00", total_cost: "1.00" };

  it("takes the sold part out of the asset and of the total", () => {
    // 4.000 de 10.000 (40%); vende metade: 2.000 de 8.000.
    expect(weightAfterSale(position, "50", "10000.00")).toBe("25.00");
  });

  it("is zero when everything is sold and has no value when nothing is left", () => {
    expect(weightAfterSale(position, "0", "10000.00")).toBe("0.00");
    expect(weightAfterSale(position, "0", "4000.00")).toBeNull();
  });

  it("uses the cost without a quote and accepts fractions", () => {
    const crypto = { quantity: "0.5", market_value: null, total_cost: "1000.00" };
    expect(weightAfterSale(crypto, "0.25", "2000.00")).toBe("33.33");
  });
});

describe("saleTaxNotes", () => {
  it("says the profit is exempt within the limit", () => {
    expect(notes(sale({}))).toContain(
      "R$ 1.200,00, dentro do limite de R$ 20.000,00: o lucro é isento",
    );
  });

  it("says how much still fits in the exemption after the sale", () => {
    expect(notes(sale({ stock_sales_after: "12500.00" }))).toContain("ainda cabem R$ 7.500,00");
  });

  it("warns that the earlier sales of the month lose the exemption", () => {
    const text = notes(
      sale({
        loses_exemption: true,
        stock_exempt: false,
        darf: "223.73",
        due_date: "2027-01-29",
      }),
    );
    expect(text).toContain("das que você já fez no mês deixa de ser isento");
    expect(text).toContain("R$ 223,73 e vence em 29/01/2027");
  });

  it("explains used, added and deducted losses and the minimum DARF", () => {
    const losses = notes(
      sale({
        loss_changes: [
          { pool: "comum", change: "100.00" },
          { pool: "day_trade", change: "-400.00" },
        ],
      }),
    );
    expect(losses).toContain("Ficam mais R$ 100,00 de prejuízo em ações, ETFs e BDRs");
    expect(losses).toContain("Usa R$ 400,00 do prejuízo a compensar em day trade");
    expect(notes(sale({ extra_tax: "-10.00" }, { profit: "-50.00" }))).toContain(
      "diminui o imposto do mês",
    );
    expect(notes(sale({ carried_out: "8.50" }))).toContain("abaixo do mínimo");
  });

  it("says when the tax depends on another sale without its cost", () => {
    expect(notes(sale({ uncertain: true }))).toContain("outra venda com o custo incompleto");
    expect(notes(sale({}))).not.toContain("custo incompleto");
    // O custo desta venda já tem o próprio aviso.
    expect(notes(sale({ uncertain: true }, { cost_pending: true }))).not.toContain("outra venda");
  });

  it("does not blame a loss when the sale has a profit", () => {
    expect(notes(sale({ extra_tax: "-80.00" }, { day_trade: true }))).not.toContain("prejuízo");
  });

  it("does not call a loss exempt", () => {
    expect(notes(sale({ exempt: false }, { profit: "-10.00" }))).not.toContain("isento");
  });

  it("says when the tax is partial or estimated", () => {
    expect(notes(sale({ partial: true }))).toContain("não está nesta conta");
    expect(notes(sale({ estimated: true }))).toContain("data da liquidação");
  });

  it("gives the reason when the tax is not calculated", () => {
    expect(saleTaxNotes(sale(null, { tax_note: "Exterior: apuração anual." }))).toEqual([
      "Exterior: apuração anual.",
    ]);
  });

  it("does not talk about the stock limit for other assets", () => {
    expect(notes(sale({ is_stock: false, exempt: false }))).toBe("");
  });
});
