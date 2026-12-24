import { describe, expect, it } from "vitest";

import { parseRegionTarget, regionSplit } from "./region";

/** Tudo em reais no Brasil e tudo em dólar fora, salvo o que o teste disser. */
const br = (nacional: string, internacional = "0.00") => ({ nacional, internacional });
const us = (internacional: string, nacional = "0.00") => ({ nacional, internacional });

describe("regionSplit", () => {
  it("BDR em reais é exterior, e ativo em dólar marcado como nacional é Brasil", () => {
    // Exterior: 1.000 (BDR) + US$ 100 a 5,00; Brasil: 8.000 + US$ 100 a 5,00.
    expect(
      regionSplit(br("8000.00", "1000.00"), us("100.00", "100.00"), "5.00", null),
    ).toMatchObject({ exterior: "1500.00", brasil: "8500.00", exteriorPct: "15.00" });
  });

  it("só com BDR em reais, a cotação do dólar não faz falta", () => {
    expect(regionSplit(br("750.00", "250.00"), us("0.00"), null, null)?.exteriorPct).toBe("25.00");
  });

  it("converte o dólar e diz quanto falta no exterior para a meta", () => {
    // US$ 400 a 5,00 = R$ 2.000 de R$ 10.000 = 20%; 30% seriam R$ 3.000.
    expect(regionSplit(br("8000.00"), us("400.00"), "5.00", "30")).toEqual({
      exterior: "2000.00",
      brasil: "8000.00",
      exteriorPct: "20.00",
      brasilPct: "80.00",
      gap: { kind: "missing", amount: "1000.00" },
    });
  });

  it("diz quanto passou da meta, e meta zero é meta", () => {
    expect(regionSplit(br("8000.00"), us("400.00"), "5.00", "0")?.gap).toEqual({
      kind: "above",
      amount: "2000.00",
    });
  });

  it("na meta exata e sem meta", () => {
    expect(regionSplit(br("8000.00"), us("400.00"), "5.00", "20")?.gap).toEqual({
      kind: "on_target",
      amount: "0.00",
    });
    expect(regionSplit(br("8000.00"), us("400.00"), "5.00", null)?.gap).toBeNull();
  });

  it("os dois lados somam 100% mesmo com arredondamento", () => {
    const split = regionSplit(br("2.00"), us("1.00"), "1", null);
    expect([split?.exteriorPct, split?.brasilPct]).toEqual(["33.33", "66.67"]);
  });

  it("sem nada em dólar não precisa da cotação; com dólar e sem cotação, não converte", () => {
    expect(regionSplit(br("100.00"), us("0.00"), null, "10")).toMatchObject({
      exteriorPct: "0.00",
      gap: { kind: "missing", amount: "10.00" },
    });
    expect(regionSplit(br("100.00"), us("1.00"), null, "10")).toBeNull();
    expect(regionSplit(br("100.00"), us("1.00"), "cinco", "10")).toBeNull();
  });

  it("sem patrimônio não há parte a mostrar", () => {
    expect(regionSplit(br("0.00"), us("0.00"), "5.00", "10")).toBeNull();
  });
});

describe("parseRegionTarget", () => {
  it("aceita de 0 a 100 com até duas casas; vazio tira a meta; o resto é inválido", () => {
    expect(["30", "12,5", "0", "100", "", " "].map(parseRegionTarget)).toEqual([
      { value: "30" },
      { value: "12.5" },
      { value: "0" },
      { value: "100" },
      { value: null },
      { value: null },
    ]);
    expect(["100,01", "-1", "abc"].map(parseRegionTarget)).toEqual([null, null, null]);
  });
});
