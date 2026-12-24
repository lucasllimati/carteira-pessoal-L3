import { describe, expect, it } from "vitest";

import type { Position } from "./api";
import {
  dividendYield,
  formatPriceToBook,
  fundTickers,
  priceToBook,
  priceToBookNote,
  reportMonth,
} from "./fund-report";

describe("priceToBook", () => {
  it("divide o preço pelo valor patrimonial da cota", () => {
    expect(formatPriceToBook(priceToBook("98.00", "100.00") ?? 0)).toBe("0,98");
    expect(priceToBook(null, "100.00")).toBeNull();
  });

  it("não compara cotas diferentes nem divide por zero", () => {
    expect(priceToBook("10.00", "1000.00")).toBeNull(); // desdobrou depois do informe
    expect(priceToBook("100.00", "1.00")).toBeNull();
    expect(priceToBook("100.00", "0")).toBeNull();
    expect(priceToBook("0", "0")).toBeNull();
  });

  it("explica sem julgar", () => {
    expect(priceToBookNote(0.98)).toBe("Preço 2% abaixo do patrimônio");
    expect(priceToBookNote(1.1)).toBe("Preço 10% acima do patrimônio");
    expect(priceToBookNote(1.001)).toBe("Preço igual ao patrimônio");
  });
});

describe("dividendYield", () => {
  it("é o pago em 12 meses sobre o preço de hoje", () => {
    expect(dividendYield("12", "100.00")).toBe("12,00%");
    expect(dividendYield("12", null)).toBeNull();
    expect(dividendYield("12", "0")).toBeNull();
  });
});

describe("reportMonth", () => {
  it("não volta um mês por causa do fuso", () => {
    expect(reportMonth("2026-11-01")).toBe("novembro de 2026");
    expect(reportMonth("2026-09-30")).toBe("setembro de 2026");
  });
});

describe("fundTickers", () => {
  it("só os FIIs", () => {
    const list = [
      { ticker: "KNRI11", asset_class: "fiis" },
      { ticker: "ITSA4", asset_class: "acoes" },
      { ticker: "HGLG11", asset_class: "fiis" },
    ] as Position[];
    expect(fundTickers(list)).toEqual(["HGLG11", "KNRI11"]);
  });
});
