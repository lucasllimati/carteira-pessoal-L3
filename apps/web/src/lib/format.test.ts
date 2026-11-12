import { describe, expect, it } from "vitest";

import { formatMoney } from "./format";

describe("formatMoney", () => {
  it("formata BRL no padrão pt-BR", () => {
    expect(formatMoney("1234.56", "BRL").replace(/\s/g, " ")).toBe("R$ 1.234,56");
  });

  it("oculta valores no modo privacidade", () => {
    expect(formatMoney("1234.56", "BRL", true)).toBe("•••••");
  });
});
