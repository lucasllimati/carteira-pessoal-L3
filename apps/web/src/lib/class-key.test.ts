import { describe, expect, it } from "vitest";

import type { CustomClass } from "./api";
import {
  CLASS_IDEAS,
  classColor,
  classKey,
  classNameOf,
  classOptions,
  heldClasses,
} from "./class-key";
import { CLASS_COLOR, CLASSES_BY_CURRENCY } from "./classes";

const BONDS: CustomClass = {
  id: "c1",
  name: "Renda fixa no exterior",
  currency: "USD",
  base_class: "etfs_exterior",
};

describe("classKey", () => {
  it("a criada usa o id e o nome dela, num tom próprio da cor da base", () => {
    const of = {
      asset_class: "etfs_exterior",
      custom_class: { id: "c1", name: BONDS.name },
    } as const;
    expect(classKey(of)).toBe("c1");
    expect(classNameOf(of)).toBe("Renda fixa no exterior");
    expect(classColor(of)).toContain(CLASS_COLOR.etfs_exterior);
    expect(classColor(of)).not.toBe(CLASS_COLOR.etfs_exterior);
  });

  it("duas criadas com a mesma base têm tons diferentes, iguais em toda tela", () => {
    const other: CustomClass = { ...BONDS, id: "c2", name: "Ouro no exterior" };
    const colorOf = ({ id, name }: CustomClass, all: CustomClass[]) =>
      classColor({ asset_class: "etfs_exterior", custom_class: { id, name } }, all);
    expect(colorOf(BONDS, [BONDS, other])).not.toBe(colorOf(other, [BONDS, other]));
    expect(colorOf(other, [other, BONDS])).toBe(colorOf(other, [BONDS, other]));
  });

  it("a fixa usa o nome de sempre", () => {
    expect(classKey({ asset_class: "acoes", custom_class: null })).toBe("acoes");
    expect(classNameOf({ asset_class: "acoes" })).toBe("Ações");
  });
});

describe("classOptions", () => {
  it("põe a criada logo depois da base, só na moeda dela", () => {
    expect(classOptions("USD", [BONDS]).map(classNameOf).slice(0, 4)).toEqual([
      "Stocks",
      "ETFs exterior",
      "Renda fixa no exterior",
      "REITs",
    ]);
    expect(classOptions("BRL", [BONDS])).toHaveLength(CLASSES_BY_CURRENCY.BRL.length);
  });
});

describe("heldClasses", () => {
  const items = [
    { asset_class: "etfs_exterior", custom_class: { id: "c1", name: "x" }, currency: "USD" },
    { asset_class: "fiis", currency: "BRL" },
    { asset_class: "acoes", currency: "BRL" },
    { asset_class: "fiis", currency: "BRL" },
  ] as const;

  it("traz só as que têm ativo, sem repetir e na ordem de sempre", () => {
    expect(heldClasses(items, [BONDS]).map(classNameOf)).toEqual([
      "Ações",
      "FIIs",
      "Renda fixa no exterior",
    ]);
    expect(heldClasses(items, [BONDS], "USD").map(classKey)).toEqual(["c1"]);
  });
});

describe("CLASS_IDEAS", () => {
  it("a classe-base de cada ideia existe na moeda", () => {
    for (const currency of ["BRL", "USD"] as const) {
      for (const idea of CLASS_IDEAS[currency]) {
        expect(CLASSES_BY_CURRENCY[currency]).toContain(idea.base);
      }
    }
  });
});
