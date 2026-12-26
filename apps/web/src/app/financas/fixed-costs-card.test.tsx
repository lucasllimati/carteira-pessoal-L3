import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { FixedCosts } from "@/lib/fixed-costs";

import { FixedCostsCard } from "./fixed-costs-card";

const COSTS: FixedCosts = {
  bills: [{ id: "1", name: "Aluguel", amount: "1500.00" }],
  fixed: "1500.00",
  shareOfIncome: "30.0",
  yearAgo: "1200.00",
  variable: null,
};
const text = (costs = COSTS, hidden = false) =>
  renderToStaticMarkup(<FixedCostsCard costs={costs} month="2026-11" hidden={hidden} />).replaceAll(
    "\u00a0",
    " ",
  );

describe("FixedCostsCard", () => {
  it("mostra o fixo, a parte da renda e a mudança no ano", () => {
    expect(text()).toContain("R$ 1.500,00");
    expect(text()).toContain("da sua renda média");
    expect(text()).toContain("R$ 300,00 a mais agora");
    expect(text()).toContain("só com o mês fechado");
  });

  it("convida a cadastrar sem recorrentes e esconde os valores", () => {
    expect(text({ ...COSTS, bills: [] })).toContain("Cadastre aluguel");
    expect(text(COSTS, true)).not.toMatch(/1\.500|300,00|30,0/);
  });
});
