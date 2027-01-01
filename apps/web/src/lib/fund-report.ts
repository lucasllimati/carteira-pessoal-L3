/** Dados dos FIIs nos informes da CVM: preço sobre o valor patrimonial e o texto da vacância. */
import type { FundMonth, FundReport, Position } from "./api";
import { formatPercent, formatShare, toChartNumber } from "./format";

/** Fora disso o preço e o valor patrimonial não são da mesma cota (desdobramento, erro). */
const COMPARABLE = { min: 0.1, max: 10 };
const MAX_REQUEST = 100;

const twoPlaces = new Intl.NumberFormat("pt-BR", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

/** P/VP: quanto se paga por R$ 1 de patrimônio. `null` sem cotação ou sem comparação possível. */
export function priceToBook(price: string | null, bookValue: string): number | null {
  if (price === null) return null;
  const result = toChartNumber(price) / toChartNumber(bookValue);
  return result >= COMPARABLE.min && result <= COMPARABLE.max ? result : null;
}

export const formatPriceToBook = (value: number) => twoPlaces.format(value);

/** "2% abaixo do patrimônio": o que o P/VP quer dizer, sem dizer se é bom ou ruim. */
export function priceToBookNote(value: number): string {
  const percent = Math.round((value - 1) * 100);
  if (percent === 0) return "Preço igual ao patrimônio";
  return `Preço ${Math.abs(percent)}% ${percent > 0 ? "acima" : "abaixo"} do patrimônio`;
}

/** Quanto pagou em 12 meses sobre o preço de hoje, em %; `null` sem cotação. */
export function dividendYield(paid: string, price: string | null): string | null {
  const by = price === null ? 0 : toChartNumber(price);
  return by > 0 ? formatShare(String((toChartNumber(paid) / by) * 100)) : null;
}

/** "novembro de 2026", do dia 1º ou do último dia do mês (ISO). */
export const reportMonth = (iso: string) =>
  new Intl.DateTimeFormat("pt-BR", { month: "long", year: "numeric", timeZone: "UTC" }).format(
    new Date(`${iso}T00:00:00Z`),
  );

/** Os FIIs da lista para perguntar à API. */
export const fundTickers = (positions: readonly Pick<Position, "ticker" | "asset_class">[]) =>
  positions
    .filter((p) => p.asset_class === "fiis")
    .map((p) => p.ticker)
    .sort()
    .slice(0, MAX_REQUEST);

export const bookValues = (items: FundReport[]) =>
  new Map(items.map((item) => [item.ticker, item.book_value]));

/** Os meses de menor e de maior P/VP (o mais antigo, no empate); `null` sem nenhum P/VP. */
export function extremes(months: FundMonth[]): { low: FundMonth; high: FundMonth } | null {
  const known = months.filter((m) => m.price_to_book !== null);
  if (known.length === 0) return null;
  const at = (m: FundMonth) => toChartNumber(m.price_to_book ?? "0");
  return {
    low: known.reduce((best, m) => (at(m) < at(best) ? m : best)),
    high: known.reduce((best, m) => (at(m) > at(best) ? m : best)),
  };
}

/** Quanto o valor patrimonial mudou contra o mesmo mês do ano anterior; `null` sem esse mês. */
export function yearChange(months: FundMonth[]): string | null {
  const last = months.at(-1);
  if (!last) return null;
  const yearBefore = `${Number(last.month.slice(0, 4)) - 1}${last.month.slice(4)}`;
  const before = months.find((m) => m.month === yearBefore);
  if (!before || toChartNumber(before.book_value) === 0) return null;
  const pct = (toChartNumber(last.book_value) / toChartNumber(before.book_value) - 1) * 100;
  return formatPercent(pct.toFixed(2));
}
