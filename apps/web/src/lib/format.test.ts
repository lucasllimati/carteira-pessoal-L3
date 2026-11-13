import { describe, expect, it } from "vitest";

import { formatDate, formatMoney, formatPercent, formatQuantity, isNegative } from "./format";

const plain = (text: string) => text.replace(/\s/g, " ");

describe("formatMoney", () => {
  it("formata BRL no padrão pt-BR", () => {
    expect(plain(formatMoney("1234.56", "BRL"))).toBe("R$ 1.234,56");
  });

  it("formata USD", () => {
    expect(plain(formatMoney("10.5", "USD"))).toBe("US$ 10,50");
  });

  it("oculta valores no modo privacidade", () => {
    expect(formatMoney("1234.56", "BRL", true)).toBe("•••••");
  });
});

describe("formatQuantity", () => {
  it("mostra frações sem zeros sobrando", () => {
    expect(formatQuantity("1000")).toBe("1.000");
    expect(formatQuantity("0.5")).toBe("0,5");
  });

  it("oculta no modo privacidade", () => {
    expect(formatQuantity("10", true)).toBe("•••••");
  });
});

describe("formatDate", () => {
  it("converte data ISO para dd/mm/aaaa sem deslocar o dia", () => {
    expect(formatDate("2026-01-15")).toBe("15/01/2026");
  });
});

describe("isNegative", () => {
  it("identifica prejuízo", () => {
    expect(isNegative("-0.01")).toBe(true);
    expect(isNegative("0.00")).toBe(false);
    expect(isNegative("-0.00")).toBe(false);
    expect(isNegative("5")).toBe(false);
  });
});

describe("formatPercent", () => {
  it("mostra sinal e duas casas", () => {
    expect(formatPercent("20")).toBe("+20,00%");
    expect(formatPercent("-3.5")).toBe("-3,50%");
    expect(formatPercent("0")).toBe("0,00%");
  });

  it("oculta no modo privacidade", () => {
    expect(formatPercent("20", true)).toBe("•••••");
  });
});
