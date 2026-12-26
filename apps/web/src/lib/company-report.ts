/** Preço das ações contra o lucro e o patrimônio do balanço entregue à CVM. */
import type { CompanyReport, CorporateEventItem, Position } from "./api";
import { formatDate, toChartNumber } from "./format";

/** Fora disso o preço e o balanço não são da mesma ação (desdobramento, erro de unidade). */
const COMPARABLE = { min: 0.02, max: 60 };
const MAX_REQUEST = 100;

export type Multiples = {
  /** Preço ÷ lucro de 12 meses por ação: anos de lucro que o preço paga. */
  priceToEarnings: number | null;
  /** Preço ÷ patrimônio por ação. */
  priceToBook: number | null;
  /** Lucro de 12 meses sobre o patrimônio, em %. */
  returnOnEquity: number | null;
  /** Por que falta número, ou o que lembrar ao ler; `null` sem nada a dizer. */
  note: string | null;
};

/**
 * O que mudou a quantidade de ações depois do balanço, pelos eventos da pessoa. Desdobramento e
 * grupamento tornam o preço incomparável; a bonificação muda pouco e só pede um aviso.
 */
export function changeAfter(
  events: readonly CorporateEventItem[],
  report: CompanyReport,
): "split" | "bonus" | null {
  const kinds = events
    .filter((e) => e.ticker === report.ticker && e.event_date > report.reference)
    .map((e) => e.kind);
  if (kinds.includes("split") || kinds.includes("reverse_split")) return "split";
  return kinds.includes("bonus") ? "bonus" : null;
}

export function multiplesOf(
  price: string | null,
  report: CompanyReport,
  change: "split" | "bonus" | null = null,
): Multiples {
  const book = toChartNumber(report.book_value);
  const profit = report.profit === null ? null : toChartNumber(report.profit);
  const returnOnEquity = profit === null || book <= 0 ? null : (profit / book) * 100;
  const blank = { priceToEarnings: null, priceToBook: null, returnOnEquity };
  if (price === null) return { ...blank, note: "Ligue as cotações para ver" };
  const paid = toChartNumber(price);
  const ratio = book === 0 ? 0 : Math.abs(paid / book);
  if (change === "split" || ratio < COMPARABLE.min || ratio > COMPARABLE.max) {
    return {
      ...blank,
      note:
        change === "split"
          ? "Houve desdobramento ou grupamento depois do balanço: volta no próximo"
          : "O preço e o balanço não parecem da mesma ação",
    };
  }
  return {
    priceToEarnings: profit === null || profit <= 0 ? null : paid / profit,
    priceToBook: book > 0 ? paid / book : null,
    returnOnEquity,
    note:
      change === "bonus"
        ? "Houve bonificação depois do balanço: os números reais são um pouco maiores"
        : null,
  };
}

/** "balanço de 30/09/2026". */
export const balanceDay = (report: CompanyReport) => `balanço de ${formatDate(report.reference)}`;

/** As ações e units da lista para perguntar à API. */
export const stockTickers = (positions: readonly Position[]) =>
  positions
    .filter((p) => p.asset_class === "acoes")
    .map((p) => p.ticker)
    .sort()
    .slice(0, MAX_REQUEST);
