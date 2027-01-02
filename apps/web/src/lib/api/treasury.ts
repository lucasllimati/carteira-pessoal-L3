/** Taxas do Tesouro Direto para quem compra hoje (ADR 0063). */
import { request } from "./client";

export type TreasuryRate = {
  bond: string;
  name: string;
  maturity: string;
  /** % ao ano. No Selic, no IPCA+ e no IGP-M, o que vem por cima do índice. */
  rate: string;
  price: string;
  /** No fim do mês passado e um ano antes dele. */
  last_month: string | null;
  last_year: string | null;
  history: { date: string; rate: string }[];
};
export type TreasuryRates = {
  /** Nulo = o Tesouro não respondeu ou as cotações estão desligadas. */
  on_date: string | null;
  /** O IPCA+ sem juros semestrais mais perto de 10 anos. */
  reference: { name: string; rate: string } | null;
  items: TreasuryRate[];
};

export const getTreasuryRates = (quotes: boolean) =>
  request<TreasuryRates>(`/market/treasury-rates${quotes ? "?quotes=true" : ""}`);
