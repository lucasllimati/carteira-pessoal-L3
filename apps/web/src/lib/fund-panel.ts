/** Painel dos FIIs: junta a posição da pessoa com o informe da CVM e a média do P/VP. */
import type { FundAverage, FundReport, Position } from "./api";
import { toChartNumber } from "./format";
import { priceToBook } from "./fund-report";

export type FundRow = {
  position: Position;
  /** `null`: a CVM não tem o fundo (Fiagro, recibo). */
  report: FundReport | null;
  average: FundAverage | null;
  /** Preço de hoje ÷ valor patrimonial. */
  ratio: number | null;
  /** % que os rendimentos recorrentes de 12 meses, por cota, são do preço de hoje. */
  yieldPct: number | null;
  /** `null` também quando o número declarado parece ser a ocupação. */
  vacancy: number | null;
};

export type FundColumn =
  "ticker" | "value" | "ratio" | "average" | "yield" | "vacancy" | "holders" | "book";

export const FUND_COLUMNS: { key: FundColumn; label: string; hint?: string }[] = [
  { key: "ticker", label: "Fundo" },
  { key: "value", label: "Valor atual" },
  { key: "ratio", label: "P/VP hoje", hint: "Preço de hoje dividido pelo valor patrimonial" },
  { key: "average", label: "P/VP médio", hint: "Média dos meses desde 2021, ou desde que existe" },
  {
    key: "yield",
    label: "Rendeu em 12 meses",
    hint: "Rendimentos por cota dos últimos 12 meses sobre o preço de hoje",
  },
  { key: "vacancy", label: "Vacância", hint: "Área vaga dos imóveis prontos para renda" },
  { key: "holders", label: "Cotistas" },
  {
    key: "book",
    label: "Patrimônio em 12 meses",
    hint: "Quanto o valor patrimonial da cota mudou, sem contar os rendimentos pagos",
  },
];

export function fundRows(
  positions: Position[],
  reports: FundReport[],
  averages: FundAverage[],
): FundRow[] {
  const report = new Map(reports.map((item) => [item.ticker, item]));
  const average = new Map(averages.map((item) => [item.ticker, item]));
  return positions
    .filter((p) => p.asset_class === "fiis")
    .map((position) => {
      const found = report.get(position.ticker) ?? null;
      const price = position.market_price;
      const paid = position.recurring_per_share;
      return {
        position,
        report: found,
        average: average.get(position.ticker) ?? null,
        ratio: found && priceToBook(price, found.book_value),
        yieldPct:
          price === null || paid === null || toChartNumber(price) <= 0
            ? null
            : (toChartNumber(paid) / toChartNumber(price)) * 100,
        vacancy:
          found?.vacancy && !found.vacancy.doubtful ? toChartNumber(found.vacancy.percent) : null,
      };
    });
}

const numberOf = (row: FundRow, key: FundColumn): number | null => {
  const average = row.average?.average_price_to_book ?? null;
  const change = row.average?.book_change_12m ?? null;
  switch (key) {
    case "value":
      return toChartNumber(row.position.market_value ?? row.position.total_cost);
    case "ratio":
      return row.ratio;
    case "average":
      return average === null ? null : toChartNumber(average);
    case "yield":
      return row.yieldPct;
    case "vacancy":
      return row.vacancy;
    case "holders":
      return row.report?.holders ?? null;
    case "book":
      return change === null ? null : toChartNumber(change);
    default:
      return null;
  }
};

/** Pela coluna; quem não tem o número fica no fim nos dois sentidos, e o empate vai pelo código. */
export function sortFunds(rows: FundRow[], key: FundColumn, descending: boolean): FundRow[] {
  const byTicker = (a: FundRow, b: FundRow) =>
    a.position.ticker.localeCompare(b.position.ticker, "pt-BR");
  if (key === "ticker") {
    return [...rows].sort((a, b) => (descending ? byTicker(b, a) : byTicker(a, b)));
  }
  return [...rows].sort((a, b) => {
    const [left, right] = [numberOf(a, key), numberOf(b, key)];
    if (left === null || right === null) {
      return left === right ? byTicker(a, b) : left === null ? 1 : -1;
    }
    return (descending ? right - left : left - right) || byTicker(a, b);
  });
}
