import { describe, expect, it } from "vitest";

import type { SheetTrade } from "./api";
import { describeTrade, diffTrade } from "./sheet-diff";

const hglg: SheetTrade = {
  trade_date: "2020-03-10",
  ticker: "HGLG11",
  side: "buy",
  quantity: "10",
  unit_price: "150.25",
  fees: "0.00",
  currency: "BRL",
};

describe("diffTrade", () => {
  it("mostra só o que mudou", () => {
    expect(diffTrade(hglg, { ...hglg, quantity: "100" })).toEqual([
      { label: "Quantidade", before: "10", after: "100" },
    ]);
  });

  it("não mostra dois textos iguais quando a diferença está nas últimas casas", () => {
    const [change] = diffTrade(
      { ...hglg, quantity: "0.1234567891" },
      { ...hglg, quantity: "0.1234567892" },
    );
    expect(change?.before).not.toBe(change?.after);
  });

  it("nada mudou: lista vazia", () => {
    expect(diffTrade(hglg, { ...hglg })).toEqual([]);
  });
});

it("descreve o lançamento em uma frase", () => {
  expect(describeTrade(hglg).replace(/\u00a0/g, " ")).toBe(
    "Compra de 10 a R$ 150,25 em 10/03/2020",
  );
});
