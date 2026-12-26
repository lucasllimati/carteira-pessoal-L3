/** P/L e P/VP dos ativos acompanhados, pelos balanços e informes da CVM. */
import * as api from "@/lib/api";
import type { CompanyReport, FundReport, WatchItem } from "@/lib/api";
import { balanceDay, multiplesOf } from "@/lib/company-report";
import { formatPriceToBook, priceToBook, reportMonth } from "@/lib/fund-report";

const LISTED = /^[A-Z][A-Z0-9]{3}(?:[3-8]|11)$/;

export type WatchReports = { companies: CompanyReport[]; funds: FundReport[] };

/** Só os da B3 e só com cotação: sem o preço não há o que comparar. */
export const watchCodes = (items: readonly WatchItem[]) =>
  items
    .filter((item) => item.currency === "BRL" && item.market_price !== null)
    .map((item) => item.ticker)
    .filter((ticker) => LISTED.test(ticker))
    .sort();

/** O código com 11 pode ser fundo ou unit: as duas listas respondem só pelo que têm. */
export async function loadWatchReports(codes: string[]): Promise<WatchReports> {
  if (codes.length === 0) return { companies: [], funds: [] };
  const elevens = codes.filter((code) => code.endsWith("11"));
  const [companies, funds] = await Promise.all([
    api.getCompanyReports(codes),
    elevens.length > 0 ? api.getFundReports(elevens) : null,
  ]);
  return { companies: companies.items, funds: funds?.items ?? [] };
}

/** "P/L 7,60 · P/VP 1,47 (balanço de 30/09/2026)"; `null` sem número confiável. */
export function multiplesText(item: WatchItem, reports: WatchReports): string | null {
  const fund = reports.funds.find((each) => each.ticker === item.ticker);
  if (fund) {
    const ratio = priceToBook(item.market_price, fund.book_value);
    return ratio === null
      ? null
      : `P/VP ${formatPriceToBook(ratio)} (informe de ${reportMonth(fund.reference)})`;
  }
  const company = reports.companies.find((each) => each.ticker === item.ticker);
  if (!company) return null;
  const { priceToEarnings, priceToBook: book } = multiplesOf(item.market_price, company);
  const loss = company.profit !== null && company.profit.startsWith("-");
  const parts = [
    priceToEarnings !== null
      ? `P/L ${formatPriceToBook(priceToEarnings)}`
      : loss && book !== null && "prejuízo em 12 meses",
    book !== null && `P/VP ${formatPriceToBook(book)}`,
  ].filter(Boolean);
  return parts.length === 0 ? null : `${parts.join(" · ")} (${balanceDay(company)})`;
}
