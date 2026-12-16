import { describe, expect, it } from "vitest";

import { parseRegionTarget, regionSplit } from "./region";

describe("regionSplit", () => {
  it("converte o dólar e diz quanto falta no exterior para a meta", () => {
    // US$ 400 a 5,00 = R$ 2.000 de R$ 10.000 = 20%; 30% seriam R$ 3.000.
    expect(regionSplit("8000.00", "400.00", "5.00", "30")).toEqual({
      exterior: "2000.00",
      brasil: "8000.00",
      exteriorPct: "20.00",
      brasilPct: "80.00",
      gap: { kind: "missing", amount: "1000.00" },
    });
  });

  it("diz quanto passou da meta, e meta zero é meta", () => {
    expect(regionSplit("8000.00", "400.00", "5.00", "0")?.gap).toEqual({
      kind: "above",
      amount: "2000.00",
    });
  });

  it("na meta exata e sem meta", () => {
    expect(regionSplit("8000.00", "400.00", "5.00", "20")?.gap).toEqual({
      kind: "on_target",
      amount: "0.00",
    });
    expect(regionSplit("8000.00", "400.00", "5.00", null)?.gap).toBeNull();
  });

  it("os dois lados somam 100% mesmo com arredondamento", () => {
    const split = regionSplit("2.00", "1.00", "1", null);
    expect([split?.exteriorPct, split?.brasilPct]).toEqual(["33.33", "66.67"]);
  });

  it("sem nada em dólar não precisa da cotação; com dólar e sem cotação, não converte", () => {
    expect(regionSplit("100.00", "0.00", null, "10")).toMatchObject({
      exteriorPct: "0.00",
      gap: { kind: "missing", amount: "10.00" },
    });
    expect(regionSplit("100.00", "1.00", null, "10")).toBeNull();
    expect(regionSplit("100.00", "1.00", "cinco", "10")).toBeNull();
  });

  it("sem patrimônio não há parte a mostrar", () => {
    expect(regionSplit("0.00", "0.00", "5.00", "10")).toBeNull();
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
