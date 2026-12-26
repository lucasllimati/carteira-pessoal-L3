import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { FundReport } from "@/lib/api";

import { FundReportBody } from "./fund-report-card";

const REPORT: FundReport = {
  ticker: "ZZZZ11",
  reference: "2026-11-01",
  book_value: "100",
  net_worth: "1000000.00",
  holders: 1234,
  vacancy: { reference: "2026-09-30", percent: "2.45", buildings: 1, doubtful: false },
  vacancy_before: null,
};

const render = (report: FundReport | null, price: string | null = "98.00") =>
  renderToStaticMarkup(<FundReportBody ticker="ZZZZ11" report={report} price={price} />);

describe("Dados do fundo", () => {
  it("mostra P/VP, valor patrimonial, vacância e cotistas com as datas", () => {
    const html = render(REPORT);
    for (const text of ["0,98", "2% abaixo", "novembro de 2026", "2,45%", "1 imóvel,", "1.234"]) {
      expect(html).toContain(text);
    }
  });

  it("não afirma a vacância que parece ser a ocupação", () => {
    const html = render({
      ...REPORT,
      vacancy: { reference: "2026-09-30", percent: "91.80", buildings: 19, doubtful: true },
    });
    expect(html).toContain("declarou 91,80%, que pode ser a ocupação");
  });

  it("sem cotação ou sem informe diz o motivo", () => {
    expect(render(REPORT, null)).toContain("Ligue as cotações");
    expect(render(REPORT, "1.00")).toContain("mesma cota");
    expect(render({ ...REPORT, vacancy: null, holders: null })).toContain("Sem imóvel pronto");
    expect(render(null)).toContain("A CVM não tem o informe de ZZZZ11");
  });
});
