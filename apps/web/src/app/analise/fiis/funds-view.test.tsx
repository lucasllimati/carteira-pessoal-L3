import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { FundReport, Position } from "@/lib/api";
import { fundRows } from "@/lib/fund-panel";

import { FundsTable } from "./funds-view";

const FUND = {
  ticker: "ZZZZ11",
  asset_class: "fiis",
  currency: "BRL",
  market_price: "9.00",
  market_value: "900.00",
  total_cost: "1000.00",
  recurring_per_share: "0.90",
} as Position;
const REPORT: FundReport = {
  ticker: "ZZZZ11",
  reference: "2026-11-01",
  book_value: "10.00",
  net_worth: null,
  holders: 1234,
  vacancy: { reference: "2026-09-30", percent: "2.45", buildings: 1, doubtful: false },
  vacancy_before: null,
};
const AVERAGE = {
  ticker: "ZZZZ11",
  average_price_to_book: "0.950",
  months: 60,
  book_change_12m: "1.50",
};

const render = (position = FUND, reports = [REPORT], hidden = false) =>
  renderToStaticMarkup(
    <FundsTable rows={fundRows([position], reports, [AVERAGE])} hidden={hidden} />,
  );

describe("FundsTable", () => {
  it("mostra os números do fundo e o mês do informe", () => {
    const html = render();
    for (const text of ["R$ 900,00", "0,90", "0,95", "10,00%", "2,45%", "1.234", "+1,50%"]) {
      expect(html.replaceAll("\u00a0", " ")).toContain(text);
    }
    expect(html).toContain("novembro de 2026");
  });

  it("explica o que falta: vacância duvidosa e fundo fora da CVM", () => {
    const doubtful = {
      ...REPORT,
      vacancy: { ...REPORT.vacancy!, percent: "91.80", doubtful: true },
    };
    expect(render(FUND, [doubtful])).toContain("Vacância em branco em ZZZZ11");
    expect(render(FUND, [doubtful])).not.toContain("91,80");
    expect(render(FUND, [])).toContain("não tem o informe de ZZZZ11");
  });

  it("esconde o dinheiro com os valores ocultos", () => {
    expect(render(FUND, [REPORT], true)).not.toContain("900,00");
  });
});
