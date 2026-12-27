import { describe, expect, it } from "vitest";

import type { StarterItem } from "./api";
import { preselected, starterGroups, starterResult } from "./starter";

const item = (category: string, name: string, extra: Partial<StarterItem> = {}): StarterItem => ({
  kind: "expense",
  category,
  name,
  is_fixed: false,
  has_category: true,
  owned: false,
  ...extra,
});

describe("subcategorias prontas", () => {
  it("agrupa por categoria, na ordem, sem misturar gasto e receita", () => {
    const groups = starterGroups([
      item("Saúde", "Farmácia"),
      item("Filhos", "Mesada", { has_category: false }),
      item("Saúde", "Exames"),
      item("Saúde", "Reembolso", { kind: "income" }),
    ]);
    expect(groups.map((g) => [g.kind, g.category, g.isNew, g.items.length])).toEqual([
      ["expense", "Saúde", false, 2],
      ["expense", "Filhos", true, 1],
      ["income", "Saúde", false, 1],
    ]);
  });

  it("marca só o que falta numa categoria que já existe", () => {
    const chosen = preselected([
      item("Saúde", "Farmácia"),
      item("Saúde", "Exames", { owned: true }),
      item("Filhos", "Mesada", { has_category: false }),
    ]);
    expect([...chosen]).toEqual(["expense|Saúde|Farmácia"]);
  });

  it("conta o que foi criado e preenchido", () => {
    expect(starterResult({ created: 1, filled: 0 })).toBe("1 subcategoria criada.");
    expect(starterResult({ created: 0, filled: 2 })).toBe(
      "Nenhuma subcategoria nova. 2 lançamentos ganharam subcategoria.",
    );
  });
});
