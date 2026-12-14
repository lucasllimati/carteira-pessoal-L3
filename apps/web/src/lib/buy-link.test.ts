import { describe, expect, it } from "vitest";

import { buyFromParams, buyHref, opensPlan, PLAN_HREF } from "./buy-link";

const params = (query: string) => new URLSearchParams(query);

describe("buyHref", () => {
  it("leva o ativo, a quantidade sugerida, o preço e a moeda para o formulário", () => {
    expect(buyHref({ ticker: "ITSA4", quantity: "12", price: "10.5", currency: "BRL" })).toBe(
      "/lancamentos?novo=1&ativo=ITSA4&qtd=12&preco=10.5&moeda=BRL",
    );
  });

  it("só com o ativo, é o mesmo link da compra que faltou", () => {
    expect(buyHref({ ticker: "BRK.B" })).toBe("/lancamentos?novo=1&ativo=BRK.B");
  });
});

describe("PLAN_HREF", () => {
  it("abre Posições com o plano de aporte aberto", () => {
    expect(PLAN_HREF.startsWith("/carteira?")).toBe(true);
    expect(opensPlan(PLAN_HREF.slice(PLAN_HREF.indexOf("?")))).toBe(true);
    expect(opensPlan("?aporte=0")).toBe(false);
    expect(opensPlan("")).toBe(false);
  });
});

describe("buyFromParams", () => {
  it("lê de volta o que o link levou", () => {
    expect(buyFromParams(params("novo=1&ativo=itsa4&qtd=12&preco=10.5&moeda=USD"))).toEqual({
      ticker: "ITSA4",
      quantity: "12",
      unitPrice: "10.5",
      currency: "USD",
    });
  });

  it("ignora o que não é número ou moeda válida (nada da URL vai cru para o formulário)", () => {
    expect(buyFromParams(params("ativo=ITSA4&qtd=-3&preco=1e9&moeda=EUR"))).toEqual({
      ticker: "ITSA4",
      quantity: null,
      unitPrice: null,
      currency: null,
    });
    expect(buyFromParams(params("ativo=ITSA4&qtd=0&preco=abc"))?.quantity).toBeNull();
  });

  it("sem ativo válido, nada", () => {
    expect(buyFromParams(params("qtd=10"))).toBeNull();
    expect(buyFromParams(params("ativo=<script>"))).toBeNull();
  });
});
