/** Lucro e patrimônio da empresa ano a ano (dado público da CVM), prontos para o gráfico. */
import type { CompanyYear } from "./api";
import { formatPercent, toChartNumber } from "./format";

export type CompanyYearRow = {
  year: number;
  profit: number;
  equity: number;
  /** Lucro ÷ patrimônio do fim do ano, em %; `null` com patrimônio zerado ou negativo. */
  roe: string | null;
  /** "+12,34%"; em palavras quando um dos anos é de prejuízo; `null` sem ano anterior. */
  change: string | null;
};

function changeText(now: number, before: number | undefined): string | null {
  if (before === undefined) return null;
  if (before > 0 && now > 0) return formatPercent((((now - before) / before) * 100).toFixed(2));
  if (before <= 0 && now > 0) return "voltou ao lucro";
  if (before > 0) return "virou prejuízo";
  return now < before ? "prejuízo maior" : "prejuízo menor";
}

export function companyYears(years: readonly CompanyYear[]): CompanyYearRow[] {
  const profits = new Map(years.map((y) => [y.year, toChartNumber(y.profit)]));
  return years.map((y) => {
    const [profit, equity] = [toChartNumber(y.profit), toChartNumber(y.equity)];
    return {
      year: y.year,
      profit,
      equity,
      roe: equity > 0 ? ((profit / equity) * 100).toFixed(2) : null,
      change: changeText(profit, profits.get(y.year - 1)),
    };
  });
}
