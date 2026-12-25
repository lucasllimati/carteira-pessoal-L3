import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { LossUseItem, Position, SaleSimulationTax } from "@/lib/api";

import { losingPrices, LossUseList } from "./loss-use-card";

const TAX = {
  extra_tax: "0.00",
  loss_changes: [],
  loses_exemption: false,
  uncertain: false,
  estimated: false,
} as unknown as SaleSimulationTax;
const item = (tax: Partial<SaleSimulationTax>, more: Partial<LossUseItem> = {}): LossUseItem => ({
  ticker: "ITSA4",
  pool: "comum",
  loss: "500.00",
  cost_pending: false,
  tax: { ...TAX, ...tax },
  ...more,
});
const text = (items: LossUseItem[], hidden = false) =>
  renderToStaticMarkup(<LossUseList items={items} disclaimer="Confira." hidden={hidden} />)
    .replace(/<[^>]+>/g, " ")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ");

describe("prejuízo que pode ser usado", () => {
  it("diz quanto o imposto cai e que não é recomendação", () => {
    const shown = text([item({ extra_tax: "-75.00" })]);

    expect(shown).toContain("prejuízo de R$ 500,00");
    expect(shown).toContain("O imposto do mês cai R$ 75,00.");
    expect(shown).toContain("Não é recomendação de venda. Confira.");
  });

  it("avisa quando vender no prejuízo aumenta o imposto", () => {
    const shown = text([item({ extra_tax: "75.00", loses_exemption: true })]);

    expect(shown).toContain("O imposto do mês sobe R$ 75,00: as vendas passam do limite");
  });

  it("diz em qual grupo o prejuízo fica para depois", () => {
    const shown = text([item({ loss_changes: [{ pool: "fii", change: "200.00" }] })]);

    expect(shown).toContain("Ficam R$ 200,00 para abater de lucros futuros de FIIs.");
  });

  it("sem efeito, diz isso; custo incompleto e valores ocultos", () => {
    const shown = text([item({}, { cost_pending: true })], true);

    expect(shown).toContain("Não muda o imposto do mês.");
    expect(shown).toContain("O preço médio está incompleto");
    expect(shown).not.toContain("500,00");
  });

  it("pede só as posições em reais no negativo, da maior perda para a menor", () => {
    const position = (ticker: string, profit: string | null, currency = "BRL") =>
      ({
        ticker,
        currency,
        market_price: profit === null ? null : "9.00",
        unrealized_profit: profit,
      }) as Position;

    expect(
      losingPrices([
        position("ITSA4", "-10.00"),
        position("PETR4", "50.00"),
        position("HGLG11", "-200.00"),
        position("VOO", "-5.00", "USD"),
        position("VALE3", null),
      ]).map((entry) => entry.ticker),
    ).toEqual(["HGLG11", "ITSA4"]);
  });
});
