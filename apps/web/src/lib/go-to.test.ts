import { existsSync } from "node:fs";

import { describe, expect, it } from "vitest";

import { TAB_SLUGS } from "./finance";
import { filterDestinations, FINANCE_SHORTCUTS } from "./go-to";

const items = [
  { href: "/", label: "Visão geral" },
  { href: "/proventos", label: "Proventos" },
  { href: "/imposto", label: "Imposto de renda" },
  { href: "/aluguel", label: "Aluguel de ativos" },
];

describe("filterDestinations", () => {
  it("texto vazio devolve tudo", () => {
    expect(filterDestinations(items, "  ")).toEqual(items);
  });

  it("ignora acento e maiúsculas", () => {
    expect(filterDestinations(items, "VISAO").map((i) => i.href)).toEqual(["/"]);
  });

  it("casa o início de qualquer palavra antes do meio do texto", () => {
    expect(filterDestinations(items, "ren").map((i) => i.href)).toEqual(["/imposto"]);
    expect(filterDestinations(items, "al").map((i) => i.href)).toEqual(["/aluguel", "/"]);
  });

  it("acha a conciliação, e cada atalho abre uma aba ou página que existe", () => {
    for (const word of ["conciliar", "reembolso", "caixinha"])
      expect(filterDestinations(FINANCE_SHORTCUTS, word)[0].href).toBe("/financas?aba=conciliar");
    for (const { href } of FINANCE_SHORTCUTS) {
      const slug = href.split("?aba=")[1];
      if (slug) expect(TAB_SLUGS).toHaveProperty(slug);
      else expect(existsSync(`src/app${href}/page.tsx`), href).toBe(true);
    }
  });

  it("sem resultado devolve vazio", () => {
    expect(filterDestinations(items, "xyz")).toEqual([]);
  });
});
