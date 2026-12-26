/** Painel das ações: junta a posição da pessoa com o balanço da CVM. */
import type { CompanyReport, CorporateEventItem, Position } from "./api";
import { changeAfter, type Multiples, multiplesOf } from "./company-report";
import { toChartNumber } from "./format";

export type StockRow = {
  position: Position;
  /** `null`: sem balanço que confira na CVM. */
  report: CompanyReport | null;
  multiples: Multiples | null;
  /** % que os proventos recorrentes de 12 meses, por ação, são do preço de hoje. */
  yieldPct: number | null;
};

export type StockColumn = "ticker" | "value" | "earnings" | "book" | "equity" | "yield";

export const STOCK_COLUMNS: { key: StockColumn; label: string; hint?: string }[] = [
  { key: "ticker", label: "Ação" },
  { key: "value", label: "Valor atual" },
  { key: "earnings", label: "P/L", hint: "Preço de hoje dividido pelo lucro de 12 meses por ação" },
  { key: "book", label: "P/VP", hint: "Preço de hoje dividido pelo patrimônio por ação" },
  {
    key: "equity",
    label: "Lucro sobre o patrimônio",
    hint: "Lucro de 12 meses ÷ patrimônio (ROE)",
  },
  {
    key: "yield",
    label: "Rendeu em 12 meses",
    hint: "Proventos por ação dos últimos 12 meses sobre o preço de hoje",
  },
];

export function stockRows(
  positions: readonly Position[],
  reports: readonly CompanyReport[],
  events: readonly CorporateEventItem[],
): StockRow[] {
  const byTicker = new Map(reports.map((item) => [item.ticker, item]));
  return positions
    .filter((p) => p.asset_class === "acoes")
    .map((position) => {
      const report = byTicker.get(position.ticker) ?? null;
      const { market_price: price, recurring_per_share: paid } = position;
      return {
        position,
        report,
        multiples: report && multiplesOf(price, report, changeAfter(events, report)),
        yieldPct:
          price === null || paid === null || toChartNumber(price) <= 0
            ? null
            : (toChartNumber(paid) / toChartNumber(price)) * 100,
      };
    });
}

export function stockNumber(row: StockRow, key: StockColumn): number | null {
  switch (key) {
    case "value":
      return toChartNumber(row.position.market_value ?? row.position.total_cost);
    case "earnings":
      return row.multiples?.priceToEarnings ?? null;
    case "book":
      return row.multiples?.priceToBook ?? null;
    case "equity":
      return row.multiples?.returnOnEquity ?? null;
    case "yield":
      return row.yieldPct;
    default:
      return null;
  }
}
