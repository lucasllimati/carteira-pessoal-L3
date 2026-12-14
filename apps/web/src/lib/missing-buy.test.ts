import { describe, expect, it } from "vitest";

import { missingBuyHref, missingBuyTicker, tickerFromParam } from "./missing-buy";

describe("missingBuyTicker", () => {
  it("finds the asset in a statement rejection", () => {
    expect(missingBuyTicker("Não entrou (ITSA4): Venda de ITSA4 maior que a posição.")).toBe(
      "ITSA4",
    );
  });

  it("finds the asset in the CSV oversell error", () => {
    expect(missingBuyTicker("Venda de BOVA11 maior que a posição em carteira.")).toBe("BOVA11");
  });

  it("finds the asset in a split without position", () => {
    expect(missingBuyTicker("Desdobro ou grupamento de WEGE3 sem posição em carteira.")).toBe(
      "WEGE3",
    );
  });

  it("ignores other errors", () => {
    expect(missingBuyTicker("Arquivo maior que 2 MB.")).toBeNull();
    expect(missingBuyTicker("Linha 3: data inválida")).toBeNull();
  });
});

describe("missingBuyHref", () => {
  it("opens a new buy for the asset", () => {
    expect(missingBuyHref("BRK.B")).toBe("/lancamentos?novo=1&ativo=BRK.B");
  });
});

describe("tickerFromParam", () => {
  it("accepts a valid code and normalizes case", () => {
    expect(tickerFromParam(" itsa4 ")).toBe("ITSA4");
  });

  it("rejects anything that is not a code", () => {
    expect(tickerFromParam(null)).toBeNull();
    expect(tickerFromParam("<script>")).toBeNull();
    expect(tickerFromParam("A".repeat(13))).toBeNull();
  });
});
