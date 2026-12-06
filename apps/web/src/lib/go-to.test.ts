import { describe, expect, it } from "vitest";

import { filterDestinations } from "./go-to";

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

  it("sem resultado devolve vazio", () => {
    expect(filterDestinations(items, "xyz")).toEqual([]);
  });
});
