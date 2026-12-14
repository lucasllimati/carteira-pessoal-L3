import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ContributionLine } from "./contribution-card";

const ITEM = {
  ticker: "ITSA4",
  price: "10.5",
  priceSource: "quote" as const,
  units: "3",
  cost: "31.50",
  completes: true,
  remainingUnits: "0",
  extraIncome: null,
};

describe("ContributionLine", () => {
  it("abre a compra sugerida já preenchida (ativo, quantidade, preço e moeda)", () => {
    const html = renderToStaticMarkup(
      createElement(ContributionLine, {
        item: ITEM,
        target: "goal",
        currency: "BRL",
        hidden: false,
      }),
    );

    expect(html).toContain(
      'href="/lancamentos?novo=1&amp;ativo=ITSA4&amp;qtd=3&amp;preco=10.5&amp;moeda=BRL"',
    );
    expect(html).toContain('aria-label="Lançar a compra de ITSA4"');
  });
});
