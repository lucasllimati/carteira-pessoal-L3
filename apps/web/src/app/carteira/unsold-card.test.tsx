import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { UnsoldReport, UnsoldSale } from "@/lib/api";

import { UnsoldResult } from "./unsold-card";

const SALE: UnsoldSale = {
  trade_date: "2025-03-10",
  ticker: "ITSA4",
  currency: "BRL",
  quantity: "100",
  proceeds: "1000.00",
  quantity_now: "200",
  value_now: "1200.00",
  income: "50.00",
  difference: "250.00",
};
const text = (report: Partial<UnsoldReport>, hidden = false) =>
  renderToStaticMarkup(
    <UnsoldResult report={{ items: [], missing: [], left_out: 0, ...report }} hidden={hidden} />,
  )
    .replace(/<[^>]+>/g, " ")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ");

describe("e se eu não tivesse vendido?", () => {
  it("mostra a venda, o valor de hoje e a diferença", () => {
    const shown = text({ items: [SALE] });

    expect(shown).toContain("vendido em 10/03/2025 por R$ 1.000,00");
    expect(shown).toContain("Hoje valeria R$ 1.200,00 (200 ações depois de desdobramentos)");
    expect(shown).toContain("mais R$ 50,00 de proventos");
    expect(shown).toContain("ficar teria rendido mais");
  });

  it("diz quando vender foi melhor, sem somar moedas", () => {
    const fell = { ...SALE, quantity_now: "100", income: "0.00", difference: "-300.00" };
    const shown = text({ items: [fell, { ...SALE, currency: "USD" }] });

    expect(shown).toContain("vender foi melhor");
    expect(shown).toContain("ficar teria rendido mais");
    expect(shown).not.toContain("0,00 de proventos,");
  });

  it("avisa o que ficou de fora e respeita o ocultar", () => {
    const shown = text({ items: [SALE], missing: ["SUMIU3"], left_out: 2 }, true);

    expect(shown).toContain("Sem dados públicos agora: SUMIU3");
    expect(shown).toContain("2 mais antigas ficaram de fora");
    expect(shown).not.toMatch(/R\$|rendido mais/);
    expect(text({})).toContain("Nenhuma venda para comparar");
  });
});
