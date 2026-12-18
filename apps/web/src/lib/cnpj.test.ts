import { describe, expect, it } from "vitest";

import { formatCnpj } from "./cnpj";

describe("formatCnpj", () => {
  it("põe a pontuação de sempre, também no CNPJ com letras", () => {
    expect(formatCnpj("11222333000181")).toBe("11.222.333/0001-81");
    expect(formatCnpj("12ABC34501DE35")).toBe("12.ABC.345/01DE-35");
  });

  it("devolve como veio o que não tem 14 posições", () => {
    expect(formatCnpj("123")).toBe("123");
  });
});
