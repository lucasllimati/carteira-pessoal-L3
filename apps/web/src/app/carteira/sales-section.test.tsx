import { renderToStaticMarkup } from "react-dom/server";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type { Sale, YearCosts } from "@/lib/api";
import type { SalesGrouping } from "@/lib/sales";

import { SalesSection } from "./sales-section";

const provider = vi.hoisted(() => ({ dollar: null as { rate: string; date: string } | null }));
vi.mock("@/components/portfolio-provider", () => ({ usePortfolio: () => provider }));
beforeEach(() => {
  provider.dollar = null;
});

const sale: Sale = {
  trade_date: "2026-03-10",
  ticker: "ITSA4",
  quantity: "10",
  proceeds: "1200.00",
  cost_basis: "1000.00",
  profit: "200.00",
  currency: "BRL",
  cost_pending: false,
};
const costs: YearCosts[] = [
  { year: 2026, currency: "BRL", amount: "3.10" },
  { year: 2025, currency: "BRL", amount: "1.05" },
];
const html = (sales: Sale[], c: YearCosts[], grouping?: SalesGrouping, hidden = false) =>
  renderToStaticMarkup(
    <SalesSection sales={sales} costs={c} hidden={hidden} initialGrouping={grouping} />,
  ).replaceAll("\u00a0", " ");

describe("SalesSection", () => {
  it("abre em cada venda, com os totais em cima", () => {
    const page = html([sale], costs);
    expect(page).toContain("10/03/2026");
    expect(page).toContain("+20,00% sobre o custo");
    expect(page).toContain("R$ 4,15");
    expect(page).not.toContain("<tfoot");
  });

  it("por ano: mostra o ano só com custos e a linha de total", () => {
    const page = html([sale], costs, "year");
    expect(page).toContain("Nenhuma venda");
    expect(page).toContain("R$ 1,05");
    expect(page).toContain("<tfoot");
  });

  it("por ativo: sem a coluna de custos do ano", () => {
    const page = html([sale], costs, "ticker");
    expect(page).toContain("Vendas por ativo");
    expect(page).not.toMatch(/<th[^>]*>Custos de negociação/);
  });

  it("sem venda, ainda mostra os custos das compras e não inventa resultado", () => {
    const page = html([], costs);
    expect(page).toContain("Nenhuma venda registrada ainda.");
    expect(page).toContain("R$ 4,15");
    expect(page).not.toContain("lucro");
    expect(html([], [])).not.toContain("Custos de negociação");
  });

  it("com as duas moedas, soma em reais e lista cada venda na moeda dela", () => {
    provider.dollar = { rate: "5.0000", date: "2026-12-24" };
    const page = html([sale, { ...sale, ticker: "VOO", currency: "USD" }], costs);
    expect(page).toContain("Tudo");
    expect(page).toContain("PTAX de 24/12/2026");
    expect(page).toContain("R$ 7.200,00"); // 1.200 + 1.200 x 5
    expect(page).toContain("US$ 1.200,00");
  });

  it("sem a cotação do dólar, não soma: mostra os reais e diz por quê", () => {
    const page = html([sale, { ...sale, ticker: "VOO", currency: "USD" }], costs);
    expect(page).toContain("Sem a cotação do dólar agora");
    expect(page).not.toContain("VOO");
    expect(page).not.toContain(">Tudo<");
  });

  it("avisa quando há custo a informar, sem percentual", () => {
    const page = html([{ ...sale, cost_pending: true }], costs, "ticker");
    expect(page).toContain("Incompleto: há venda com custo a informar");
    expect(page).not.toContain("20,00%");
  });

  it("valores ocultos não aparecem em nenhuma visão", () => {
    for (const grouping of ["sale", "year", "ticker"] as const) {
      const page = html([sale], costs, grouping, true);
      expect(page).not.toMatch(/1\.200,00|200,00|4,15|20,00%/);
    }
  });
});
