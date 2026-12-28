import { describe, expect, it } from "vitest";

import type { Subcategory } from "./api";
import { subcategoryLine, topSubcategories } from "./subcategory-spending";

const row = (subcategory_id: string, total: string) => ({
  category_id: "saude",
  subcategory_id,
  total,
});
const subs = ["a", "b", "c", "d"].map((id) => ({ id, name: `Sub ${id}` })) as Subcategory[];

describe("subcategorias do gasto", () => {
  it("fica com as três maiores e pula a que não existe mais", () => {
    const found = topSubcategories(
      [row("x", "9.00"), row("a", "8.00"), row("b", "7.00"), row("c", "6.00"), row("d", "5.00")],
      subs,
    );
    expect(subcategoryLine(found.get("saude"), (value) => value)).toBe(
      "Sub a 8.00 · Sub b 7.00 · Sub c 6.00",
    );
    expect(subcategoryLine(found.get("lazer"), (value) => value)).toBe("");
  });
});
