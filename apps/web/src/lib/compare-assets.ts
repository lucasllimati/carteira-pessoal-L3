/** Dois ativos lado a lado: o que a carteira, a CVM e as cotações dizem de cada um. */
import type {
  CompanyReport,
  CorporateEventItem,
  FundReport,
  PortfolioReturns,
  Position,
} from "./api";
import { classNameOf } from "./class-key";
import { changeAfter, multiplesOf } from "./company-report";
import { formatMoney, formatPercent, formatPrice, formatShare } from "./format";
import { dividendYield, formatPriceToBook, priceToBook } from "./fund-report";

export type CompareSide = {
  position: Position;
  company: CompanyReport | null;
  fund: FundReport | null;
  /** 12 meses só deste ativo; `null` sem cotações ou sem série. */
  returns: PortfolioReturns | null;
};
export type CompareLine = { label: string; hint?: string; values: string[] };
const NONE = "—";

/** As linhas da tabela; a que não vale para nenhum dos dois some. */
export function compareLines(
  sides: readonly CompareSide[],
  events: readonly CorporateEventItem[],
  hidden: boolean,
): CompareLine[] {
  const line = (label: string, of: (side: CompareSide) => string | null, hint?: string) => ({
    label,
    hint,
    values: sides.map((side) => of(side) ?? NONE),
  });
  const multiples = (side: CompareSide) =>
    side.company &&
    multiplesOf(side.position.market_price, side.company, changeAfter(events, side.company));
  const book = (side: CompareSide) =>
    side.fund
      ? priceToBook(side.position.market_price, side.fund.book_value)
      : (multiples(side)?.priceToBook ?? null);
  const pct = (value: string | null | undefined) => (value ? formatPercent(value) : null);
  const own = (value: string | null) => (value === null ? null : formatPercent(value, hidden));

  const lines = [
    line("Classe", ({ position }) => classNameOf(position)),
    line(
      "Preço hoje",
      ({ position: p }) => p.market_price && formatPrice(p.market_price, p.currency),
    ),
    line(
      "P/L",
      (side) => {
        const value = multiples(side)?.priceToEarnings ?? null;
        return value === null ? null : formatPriceToBook(value);
      },
      "Anos do lucro atual que o preço paga",
    ),
    line(
      "P/VP",
      (side) => {
        const value = book(side);
        return value === null ? null : formatPriceToBook(value);
      },
      "Preço dividido pelo patrimônio por ação ou cota",
    ),
    line(
      "Lucro ÷ patrimônio (ROE)",
      (side) => {
        const value = multiples(side)?.returnOnEquity ?? null;
        return value === null ? null : formatShare(value.toFixed(2));
      },
      "Quanto a empresa lucra sobre o que é dos sócios",
    ),
    line("Área vazia (vacância)", ({ fund }) =>
      fund?.vacancy ? formatShare(fund.vacancy.percent) : null,
    ),
    line(
      "Proventos em 12 meses",
      ({ position: p }) =>
        p.recurring_per_share && dividendYield(p.recurring_per_share, p.market_price),
      "O que se repete, por ação ou cota, sobre o preço de hoje",
    ),
    line(
      "Rentabilidade em 12 meses",
      ({ returns }) => pct(returns?.totals.portfolio),
      "Com proventos, só deste ativo, desde a sua primeira compra se ela for mais nova",
    ),
    line("CDI no mesmo período", ({ returns }) => pct(returns?.totals.cdi)),
    line(
      "Maior queda no período",
      ({ returns }) => pct(returns?.max_drawdown),
      "Do ponto mais alto ao mais baixo",
    ),
    line(
      "Você tem",
      ({ position: p }) => formatMoney(p.market_value ?? p.total_cost, p.currency, hidden),
      "Valor de mercado, ou o custo sem cotação",
    ),
    line("Peso na carteira", ({ position: p }) => formatShare(p.weight_pct, hidden)),
    line("Seu preço médio", ({ position: p }) => formatPrice(p.average_cost, p.currency)),
    line("Seu retorno total", ({ position: p }) => own(p.total_return_pct), "Preço e proventos"),
    line("Proventos que recebeu", ({ position: p }) =>
      formatMoney(p.income_received, p.currency, hidden),
    ),
  ];
  return lines.filter((each) => each.values.some((value) => value !== NONE));
}

/** O par da URL, só com o que a carteira tem; sem escolha, os dois maiores da mesma classe. */
export function comparePair(
  positions: readonly Position[],
  a: string | null,
  b: string | null,
): [Position, Position] | null {
  if (positions.length < 2) return null;
  const size = (p: Position) => Number(p.weight_pct);
  const sorted = [...positions].sort((x, y) => size(y) - size(x));
  const find = (code: string | null) => positions.find((p) => p.ticker === code?.toUpperCase());
  const first = find(a) ?? sorted.find((p) => p.ticker !== find(b)?.ticker) ?? sorted[0];
  const chosen = find(b);
  const others = sorted.filter((p) => p.ticker !== first.ticker);
  const second =
    chosen && chosen.ticker !== first.ticker
      ? chosen
      : (others.find((p) => p.asset_class === first.asset_class) ?? others[0]);
  return [first, second];
}
