import { describe, expect, it } from "vitest";

import {
  formatCompactMoney,
  formatCompactQuantity,
  formatClose,
  formatDate,
  formatMoney,
  formatPercent,
  formatPrice,
  formatQuantity,
  formatShare,
  isNegative,
} from "./format";

const plain = (text: string) => text.replace(/\s/g, " ");

describe("formatCompactMoney", () => {
  it("abaixo de mil não corta centavos pela metade", () => {
    const short = (value: number) => plain(formatCompactMoney(value, "BRL"));
    expect(short(853.23)).toBe("R$ 853");
    expect(short(99.9)).toBe("R$ 99,90");
    expect(short(750)).toBe("R$ 750");
    expect(short(0)).toBe("R$ 0");
    expect(short(999.9)).toBe("R$ 1.000");
    expect(short(-12500)).toBe("-R$ 12,5 mil");
  });
});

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

describe("formatCompactQuantity", () => {
  it("encurta para o eixo do gráfico", () => {
    expect(plain(formatCompactQuantity(1200))).toBe("1,2 mil");
    expect(formatCompactQuantity(150)).toBe("150");
    expect(formatCompactQuantity(0.5)).toBe("0,5");
  });

  it("não apaga as casas de uma quantidade fracionária pequena", () => {
    expect(formatCompactQuantity(0.05)).toBe("0,05");
    expect(formatCompactQuantity(0.075)).toBe("0,075");
    expect(formatCompactQuantity(0.02)).toBe("0,02");
    expect(formatCompactQuantity(-0.15)).toBe("-0,15");
  });

  it("oculta no modo privacidade", () => {
    expect(formatCompactQuantity(1200, true)).toBe("•••••");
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

describe("formatShare", () => {
  it("participação não tem sinal (não é variação)", () => {
    expect(formatShare("100.00")).toBe("100,00%");
    expect(formatShare("66.67")).toBe("66,67%");
    expect(formatShare("0.00")).toBe("0,00%");
  });

  it("respeita os valores ocultos", () => {
    expect(formatShare("50.00", true)).not.toContain("50");
  });
});

describe("formatPrice", () => {
  it("mostra as casas do preço, ao menos duas", () => {
    expect(formatPrice("10.48", "BRL")).toBe("R$ 10,48");
    expect(formatPrice("0.0123", "BRL")).toBe("R$ 0,0123");
    expect(formatPrice("100", "USD")).toBe("US$ 100,00");
  });
});

describe("formatClose", () => {
  it("corta as casas que a fonte manda a mais", () => {
    const plain = (text: string) => text.replace(/\u00a0/g, " ");
    expect(plain(formatClose("12.89999962", "BRL"))).toBe("R$ 12,90");
    expect(plain(formatClose("0.399333", "BRL"))).toBe("R$ 0,3993");
  });
});
