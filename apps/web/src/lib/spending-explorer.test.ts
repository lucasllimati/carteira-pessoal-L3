import { describe, expect, it } from "vitest";

import { slicesOf, spendByCategory, spendBySubcategory } from "./spending-explorer";

const row = (category_id: string | null, values: string[], total: string) => ({
  category_id,
  values,
  total,
  average: "0.00",
});
const name = (id: string | null) => id ?? "Sem categoria";

describe("gasto que se explora", () => {
  it("troca entre o mês e os 12 meses, do maior para o menor", () => {
    const rows = [
      row("a", ["900.00", "10.00"], "910.00"),
      row(null, ["0.00", "30.00"], "30.00"),
      row("estorno", ["0.00", "-5.00"], "-5.00"),
    ];
    const month = spendByCategory(rows, "month", name);
    expect(month.total).toBe("40.00");
    expect(month.parts.map((p) => [p.label, p.percent])).toEqual([
      ["Sem categoria", 75],
      ["a", 25],
    ]);
    expect(spendByCategory(rows, "year", name).parts[0].key).toBe("a");
  });

  it("guarda a porcentagem com as duas casas que a tela mostra", () => {
    const rows = [row("a", ["15.75"], "15.75"), row("b", ["84.25"], "84.25")];
    expect(spendByCategory(rows, "month", name).parts.map((p) => p.percent)).toEqual([
      84.25, 15.75,
    ]);
  });

  it("dentro da categoria, o que falta dizer fecha a soma", () => {
    const sub = (category_id: string, subcategory_id: string, total: string) => ({
      category_id,
      subcategory_id,
      total,
    });
    const found = spendBySubcategory(
      [sub("a", "f", "60.00"), sub("b", "x", "9.00"), sub("a", "apagada", "5.00")],
      "a",
      "100.00",
      new Map([["f", "Farmácia"]]),
    );
    expect(found.parts.map((p) => [p.label, p.total])).toEqual([
      ["Farmácia", "60.00"],
      ["Sem subcategoria", "40.00"],
    ]);
  });

  it("junta as menores numa fatia só, e nunca uma sozinha", () => {
    const many = (n: number) =>
      spendByCategory(
        Array.from({ length: n }, (_, i) => row(`c${i}`, [`${20 - i}.00`], "0.00")),
        "month",
        name,
      );
    expect(slicesOf(many(8))).toHaveLength(8);
    expect(slicesOf(many(10)).at(-1)?.label).toBe("Outras 3");
    expect(slicesOf(many(10))).toHaveLength(8);
  });
});
