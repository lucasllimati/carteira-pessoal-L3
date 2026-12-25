import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { PortfolioCost } from "@/lib/portfolio-cost";

import { CostSummary } from "./cost-card";

const COST: PortfolioCost = {
  funds: [
    { ticker: "HGLG11", value: "20000.00", pct: null, yearly: null },
    { ticker: "BOVA11", value: "10000.00", pct: "0.1", yearly: "10.00" },
  ],
  trading: "25.00",
  fees: "10.00",
  total: "35.00",
  pct: "0.09",
};
const text = (cost: PortfolioCost, hidden = false) =>
  renderToStaticMarkup(<CostSummary cost={cost} currency="BRL" hidden={hidden} year={2026} />)
    .replace(/<[^>]+>/g, " ")
    .replace(/\u00a0/g, " ")
    .replace(/\s+/g, " ");

describe("quanto custa a carteira por ano", () => {
  it("mostra o total, a parte do patrimônio e quantos fundos faltam", () => {
    const shown = text(COST);

    expect(shown).toContain("R$ 35,00");
    expect(shown).toContain("0,09% do valor de hoje");
    expect(shown).toContain("Informada em 1 de 2 fundos");
  });

  it("sem fundos, só as notas; com os valores ocultos, nenhum valor", () => {
    expect(text({ ...COST, funds: [], fees: "0.00" })).not.toContain("Taxa de administração, por");
    expect(text(COST, true)).not.toContain("35,00");
  });
});
