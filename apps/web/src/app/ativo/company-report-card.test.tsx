import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";

import type { CompanyReport, CorporateEventItem } from "@/lib/api";

import { CompanyReportBody } from "./company-report-card";

const REPORT: CompanyReport = {
  ticker: "ZZZZ3",
  reference: "2026-09-30",
  book_value: "10",
  profit: "2",
};
const render = (
  report: CompanyReport | null,
  price: string | null = "15",
  events: CorporateEventItem[] = [],
) =>
  renderToStaticMarkup(
    <CompanyReportBody ticker="ZZZZ3" report={report} price={price} events={events} />,
  ).replaceAll("\u00a0", " ");

describe("CompanyReportBody", () => {
  it("mostra P/L, P/VP, lucro, patrimônio e o dia do balanço", () => {
    for (const text of ["7,50", "1,50", "50% acima", "20,00% do patrimônio", "30/09/2026"]) {
      expect(render(REPORT)).toContain(text);
    }
  });

  it("diz por que falta: prejuízo, patrimônio negativo, cotação e balanço", () => {
    expect(render({ ...REPORT, profit: "-2" })).toContain("Prejuízo em 12 meses");
    expect(render({ ...REPORT, book_value: "-1" })).toContain("Patrimônio negativo");
    expect(render(REPORT, null)).toContain("Ligue as cotações");
    expect(render(null)).toContain("Sem número confiável para ZZZZ3");
  });

  it("avisa da bonificação e some com os números depois de um desdobramento", () => {
    const event = { ticker: "ZZZZ3", event_date: "2026-12-01" };
    expect(render(REPORT, "15", [{ ...event, kind: "bonus" } as CorporateEventItem])).toContain(
      "Houve bonificação",
    );
    const split = render(REPORT, "15", [{ ...event, kind: "split" } as CorporateEventItem]);
    expect(split).toContain("Houve desdobramento");
    expect(split).not.toContain("7,50");
  });
});
