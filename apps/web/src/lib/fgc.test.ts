import { describe, expect, it } from "vitest";

import type { AssetClass } from "./api";
import { classifyProduct, fgcCoverage, issuerOf } from "./fgc";

const holding = (
  name: string,
  current_value: string,
  asset_class: AssetClass = "renda_fixa",
  extra: { currency?: "BRL" | "USD"; closed?: boolean } = {},
) => ({
  id: name,
  name,
  current_value,
  asset_class,
  currency: "BRL" as const,
  closed: false,
  ...extra,
});

const account = (institution: string, balance: string, kind = "checking") => ({
  name: `Conta ${institution}`,
  institution,
  kind,
  balance,
  currency: "BRL" as const,
  archived: false,
});

describe("classifyProduct", () => {
  it("reconhece o que o FGC lista como garantido", () => {
    for (const name of [
      "CDB - BANCO X S/A",
      "LCI Banco Y",
      "lca banco z",
      "LCD - X - BANCO",
      "Poupança",
    ]) {
      expect(classifyProduct(name, "renda_fixa"), name).toBe("covered");
    }
  });

  it("reconhece o que fica fora", () => {
    for (const name of [
      "CRI - EMPRESA",
      "CRA XPTO",
      "DEB - EMPRESA S/A",
      "Debênture Y",
      "LF BANCO X",
    ]) {
      expect(classifyProduct(name, "renda_fixa"), name).toBe("not_covered");
    }
    expect(classifyProduct("CDB do nome", "tesouro")).toBe("not_covered");
    expect(classifyProduct("Fundo qualquer", "fundos")).toBe("not_covered");
  });

  it("sem reconhecer o produto, não chuta", () => {
    expect(classifyProduct("Dinheiro guardado", "renda_fixa")).toBe("unknown");
    expect(classifyProduct("Criptomoeda estável", "renda_fixa")).toBe("unknown");
  });
});

describe("issuerOf", () => {
  it("tira o emissor do nome no formato da B3", () => {
    expect(issuerOf("CDB - CDB0000X - BANCO EXEMPLO S/A")).toBe("BANCO EXEMPLO S/A");
    expect(issuerOf("CDB - BANCO EXEMPLO S/A")).toBe("BANCO EXEMPLO S/A");
  });

  it("sem emissor claro, devolve nulo", () => {
    expect(issuerOf("CDB 110% do CDI")).toBeNull();
    expect(issuerOf("CDB - CDB0000X")).toBeNull();
  });
});

describe("issuerOf com sufixos", () => {
  it("não confunde ano ou taxa com o banco", () => {
    expect(issuerOf("CDB - Banco Exemplo - 2028")).toBe("Banco Exemplo");
    expect(issuerOf("CDB - Banco Exemplo - 110% CDI")).toBe("Banco Exemplo");
    expect(issuerOf("CDB - Viagem - 2028")).toBeNull();
  });

  it("aceita o emissor sem 'banco' no nome quando o meio é um código", () => {
    expect(issuerOf("CDB - CDB1234XYZ - Emissora Exemplo")).toBe("Emissora Exemplo");
  });
});

describe("apelidos do mesmo banco", () => {
  it("junta a conta com o CDB do mesmo banco", () => {
    const result = fgcCoverage(
      [
        holding("CDB - A1B2C3 - ITAU UNIBANCO S.A.", "200000.00"),
        holding("CDB - D4E5F6 - CAIXA ECONOMICA FEDERAL", "200000.00"),
      ],
      [account("itau", "100000.00"), account("caixa", "100000.00")],
    );

    expect(result.groups.map((g) => [g.total, g.excess])).toEqual([
      ["300000.00", "50000.00"],
      ["300000.00", "50000.00"],
    ]);
  });
});

describe("fgcCoverage", () => {
  it("soma por emissor, mesmo escrito de formas diferentes, e aponta o que passa", () => {
    const result = fgcCoverage(
      [
        holding("CDB - A1 - BANCO EXEMPLO S/A", "200000.00"),
        holding("LCI - Banco Exemplo", "80000.50"),
        holding("CDB - OUTRO BANCO S.A.", "1000.00"),
      ],
      [],
    );

    expect(result.groups.map((g) => [g.total, g.excess, g.items.length])).toEqual([
      ["280000.50", "30000.50", 2],
      ["1000.00", "0.00", 1],
    ]);
    expect(result.protected).toBe("251000.00");
  });

  it("avisa quando o banco está a 90% do limite ou mais, sem passar dele", () => {
    const result = fgcCoverage(
      [
        holding("CDB - A1 - BANCO PERTO S/A", "230000.00"),
        holding("CDB - A2 - BANCO FOLGADO S/A", "100000.00"),
        holding("CDB - A3 - BANCO PASSOU S/A", "300000.00"),
      ],
      [],
    );

    expect(result.groups.map((g) => [g.issuer, g.near])).toEqual([
      ["BANCO PASSOU S/A", false],
      ["BANCO PERTO S/A", true],
      ["BANCO FOLGADO S/A", false],
    ]);
  });

  it("inclui conta e poupança de banco conhecido; conta de pagamento fica a conferir", () => {
    const result = fgcCoverage(
      [],
      [
        account("itau", "500.00", "savings"),
        account("mercado_pago", "300.00"),
        account("rico", "10.00"),
      ],
    );

    expect(result.groups.map((g) => [g.issuer, g.total])).toEqual([["Itaú", "500.00"]]);
    expect(result.unclear.map((i) => i.value)).toEqual(["300.00", "10.00"]);
  });

  it("deixa à parte o sem emissor, o fora da garantia, o encerrado e o dólar", () => {
    const result = fgcCoverage(
      [
        holding("CDB 110%", "300000.00"),
        holding("CRI - EMPRESA", "50.00"),
        holding("CDB - BANCO X S/A", "10.00", "renda_fixa", { closed: true }),
        holding("CDB - BANCO X S/A", "10.00", "renda_fixa", { currency: "USD" }),
      ],
      [],
    );

    expect(result.groups).toEqual([]);
    expect(result.noIssuer.map((i) => [i.label, i.excess])).toEqual([["CDB 110%", "50000.00"]]);
    expect(result.outside).toBe("50.00");
  });

  it("avisa quando o protegido passa do teto de 1 milhão", () => {
    const holdings = Array.from({ length: 5 }, (_, i) =>
      holding(`CDB - BANCO ${"ABCDE"[i]} S/A`, "250000.00"),
    );

    expect(fgcCoverage(holdings, []).aboveCeiling).toBe(true);
    expect(fgcCoverage(holdings.slice(0, 4), []).aboveCeiling).toBe(false);
  });
});

describe("caixinhas", () => {
  const box = (name: string, value: string, extra: object = {}) => ({
    ...holding(name, value),
    is_box: true,
    institution: "Inter",
    ...extra,
  });

  it("somam no banco do cadastro, junto com a conta e o CDB dele", () => {
    const result = fgcCoverage(
      [box("Viagem", "200000.00"), holding("CDB - BANCO INTER S.A.", "60000.00")],
      [account("inter", "1000.00")],
    );
    expect(result.groups).toHaveLength(1);
    expect(result.groups[0]).toMatchObject({ total: "261000.00", excess: "11000.00" });
    expect(result.boxes).toBe(1);
    expect(result.unclear).toEqual([]);
  });

  it("de fundo ou Tesouro ficam fora; sem banco, a conferir", () => {
    const result = fgcCoverage(
      [
        box("Reserva", "100.00", { description: "É de fundo DI" }),
        box("Casa", "50.00", { rate_label: "Tesouro Selic" }),
        box("Festa", "30.00", { institution: null }),
      ],
      [],
    );
    expect(result.outside).toBe("150.00");
    expect(result.unclear.map((item) => item.label)).toEqual(["Festa"]);
    expect(result.boxes).toBe(0);
  });
});
