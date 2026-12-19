import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import { ContributionLine, doneText, parseLevel } from "./contribution-card";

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

describe("nível-alvo", () => {
  it("aceita inteiros de 1 a 1.000", () => {
    expect(parseLevel(" 10 ")).toBe(10);
    expect(parseLevel("1")).toBe(1);
    expect(parseLevel("0")).toBeNull();
    expect(parseLevel("1001")).toBeNull();
    expect(parseLevel("2,5")).toBeNull();
    expect(parseLevel("")).toBeNull();
  });

  it("a linha diz o objetivo fechado", () => {
    expect(doneText("magic", 1)).toBe("chega ao número mágico");
    expect(doneText("magic", 10)).toBe("chega ao nível 10");
    expect(doneText("next", 3)).toBe("chega ao próximo nível");
    expect(doneText("goal", 1)).toBe("completa a etapa da meta");
  });

  it("a linha do nível escolhido mostra o nível", () => {
    const html = renderToStaticMarkup(
      createElement(ContributionLine, {
        item: ITEM,
        target: "magic",
        level: 10,
        currency: "BRL",
        hidden: false,
      }),
    );
    expect(html).toContain("chega ao nível 10");
  });
});
