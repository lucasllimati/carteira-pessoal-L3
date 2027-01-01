import { describe, expect, it } from "vitest";

import { shortCompany } from "./company-name";

describe("shortCompany", () => {
  it.each([
    ["Patria Investimentos Ltda", "Pátria"],
    ["Pátria Vbi Asset Management Ltda.", "Pátria VBI"],
    ["Af Invest Real Estate Administração de Recursos Ltda", "AF Invest"],
    ["BTG Pactual Serviços Financeiros S/A DTVM", "BTG Pactual"],
    ["BTG Pactual Gestora de Recursos Ltda", "BTG Pactual"],
    ["Hedge Investments Distribuidora de Títulos e Valores Mobiliários Ltda.", "Hedge"],
    ["S3 Caceis Brasil Distribuidora de Titulos e Valores Mobiliarios S.A", "S3 Caceis"],
    ["Itau Unibanco Asset Management Ltda", "Itaú"],
    ["Br-capital DTVM S.A.", "BR-Capital"],
    ["XP Investimentos CCTVM S.A.", "XP"],
  ])("casa conhecida: %s", (full, short) => {
    expect(shortCompany(full)).toBe(short);
  });

  it("fora da lista, só perde o final da razão social", () => {
    expect(shortCompany("Exemplo Norte Gestão de Recursos Ltda.")).toBe("Exemplo Norte");
    expect(shortCompany("Exemplo Distribuidora de Títulos e Valores Mobiliários S.A.")).toBe(
      "Exemplo",
    );
  });

  it("o nome que a pessoa deu e a casa em liquidação ficam inteiros", () => {
    expect(shortCompany("Pátria Investimentos")).toBe("Pátria Investimentos");
    expect(shortCompany("Minha gestora")).toBe("Minha gestora");
    const closing = "Exemplo DTVM Ltda. - Em Liquidacao Extrajudicial";
    expect(shortCompany(closing)).toBe(closing);
  });
});
