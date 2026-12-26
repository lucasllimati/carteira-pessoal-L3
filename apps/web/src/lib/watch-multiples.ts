/** P/L e P/VP dos ativos acompanhados, pelos balanços e informes da CVM. */
import * as api from "./api";
import type { CompanyReport, FundReport, WatchItem } from "./api";
import { balanceDay, multiplesOf } from "./company-report";
import { formatPriceToBook, priceToBook, reportMonth } from "./fund-report";
import { isStaleQuote } from "./stale-quotes";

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

/** P/VP de agora, do fundo ou da empresa; `null` sem número confiável. */
export function watchBook(item: WatchItem, reports: WatchReports): number | null {
  const fund = reports.funds.find((each) => each.ticker === item.ticker);
  if (fund) return priceToBook(item.market_price, fund.book_value);
  const company = reports.companies.find((each) => each.ticker === item.ticker);
  return company ? multiplesOf(item.market_price, company).priceToBook : null;
}

/** O P/VP está no máximo que a pessoa aceitou, ou abaixo. Cotação parada não avisa. */
export function belowBook(item: WatchItem, reports: WatchReports, today: string): boolean {
  if (item.max_price_to_book === null || isStaleQuote(item.quote_as_of, today)) return false;
  const book = watchBook(item, reports);
  // Compara o que a tela mostra: 0,954 aparece como 0,95 e não pode dizer que passou de 0,95.
  return (
    book !== null && Math.round(book * 100) <= Math.round(Number(item.max_price_to_book) * 100)
  );
}
