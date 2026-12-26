import { describe, expect, it } from "vitest";

import type { FundAverage, FundReport, IncomeCut } from "./api";
import { fundAlerts } from "./fund-alerts";

const vacancy = (percent: string, doubtful = false) => ({
  reference: "2026-09-30",
  percent,
  buildings: 2,
  doubtful,
});
const REPORT: FundReport = {
  ticker: "ZZZZ11",
  reference: "2026-11-01",
  book_value: "10.00",
  net_worth: null,
  holders: 10,
  vacancy: null,
  vacancy_before: null,
};
const CUT: IncomeCut = {
  ticker: "ZZZZ11",
  month: "2026-12",
  paid: "0.0800",
  usual: "0.1000",
  pct: "-20.0",
};
const book = (change: string | null): FundAverage => ({
  ticker: "ZZZZ11",
  average_price_to_book: null,
  months: 0,
  book_change_12m: change,
});
const kinds = (
  report: FundReport,
  { usual = "2026-11-01", averages = [] as FundAverage[], cuts = [] as IncomeCut[] } = {},
) =>
  fundAlerts(["ZZZZ11"], { items: [report], usual_month: usual }, averages, cuts).map(
    (alert) => alert.kind,
  );

describe("fundAlerts", () => {
  it("fundo em ordem não tem aviso", () => {
    expect(kinds(REPORT, { averages: [book("-4.99")] })).toEqual([]);
  });

  it("vacância avisa a partir de 5 pontos, e nunca com número duvidoso", () => {
    const rose = { ...REPORT, vacancy: vacancy("12.00"), vacancy_before: vacancy("7.00") };
    expect(kinds(rose)).toEqual(["vacancy"]);
    expect(kinds({ ...rose, vacancy: vacancy("11.99") })).toEqual([]);
    expect(kinds({ ...rose, vacancy: vacancy("92.00", true) })).toEqual([]);
    expect(kinds({ ...rose, vacancy_before: null })).toEqual([]);
  });

  it("põe a renda primeiro e o informe atrasado por último", () => {
    const late = { ...REPORT, reference: "2026-09-01" };
    expect(kinds(late, { averages: [book("-5.00")], cuts: [CUT] })).toEqual([
      "income",
      "book",
      "late",
    ]);
  });

  it("escreve os números por extenso", () => {
    const [cut] = fundAlerts(["ZZZZ11"], null, [], [CUT]);
    expect(cut.detail.replaceAll("\u00a0", " ")).toContain(
      "Pagou R$ 0,08 por cota em dezembro de 2026; o de costume era R$ 0,10",
    );
  });

  it("ignora fundo que não está na carteira", () => {
    expect(fundAlerts(["OUTR11"], null, [], [CUT])).toEqual([]);
  });
});
