import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { CompanyReport, Position } from "@/lib/api";
import { stockRows } from "@/lib/stock-panel";

import { StocksTable } from "./stocks-view";

const STOCK = {
  ticker: "ZZZZ3",
  asset_class: "acoes",
  currency: "BRL",
  market_price: "15.00",
  market_value: "1500.00",
  total_cost: "1000.00",
  recurring_per_share: "0.90",
} as Position;
const REPORT: CompanyReport = {
  ticker: "ZZZZ3",
  reference: "2026-09-30",
  book_value: "10",
  profit: "2",
};

const render = (reports = [REPORT], hidden = false, position = STOCK) =>
  renderToStaticMarkup(
    <StocksTable rows={stockRows([position], reports, [])} hidden={hidden} />,
  ).replaceAll("\u00a0", " ");

describe("StocksTable", () => {
  it("mostra os números e o dia do balanço", () => {
    for (const text of ["R$ 1.500,00", "7,50", "1,50", "20,00%", "6,00%", "30/09/2026"]) {
      expect(render()).toContain(text);
    }
  });

  it("explica o que falta: prejuízo e empresa sem balanço confiável", () => {
    expect(render([{ ...REPORT, profit: "-2" }])).toContain("prejuízo em 12 meses: ZZZZ3");
    expect(render([])).toContain("declarado: ZZZZ3");
  });

  it("não repete por ativo que faltam as cotações, e esconde o dinheiro oculto", () => {
    const html = render([REPORT], false, { ...STOCK, market_price: null });
    expect(html).not.toContain("Ligue as cotações");
    expect(render([REPORT], true)).not.toContain("1.500,00");
  });
});
