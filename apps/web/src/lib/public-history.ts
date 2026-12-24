import type { AssetClass, AssetPublicHistory } from "./api";

/** Classes sem código de bolsa, ou sem proventos: não há histórico público a buscar. */
const WITHOUT_HISTORY: ReadonlySet<AssetClass> = new Set([
  "renda_fixa",
  "tesouro",
  "fundos",
  "cripto",
  "caixa",
]);

export const hasPublicHistory = (assetClass: AssetClass | null) =>
  assetClass === null || !WITHOUT_HISTORY.has(assetClass);

type Split = AssetPublicHistory["splits"][number];

/** "cada ação virou 4", "10 ações viraram 1" ou, na proporção quebrada, "cada 10 viraram 11". */
export function splitText({ numerator, denominator }: Split): string {
  if (denominator === "1") return `cada ação virou ${numerator}`;
  if (numerator === "1") return `${denominator} ações viraram 1`;
  return `cada ${denominator} ações viraram ${numerator}`;
}

/** Os últimos `limit` anos **com** os sem pagamento no meio como zero, do antigo ao novo. */
export function yearColumns(
  years: AssetPublicHistory["years"],
  currentYear: number,
  limit = 10,
): { year: number; per_share: string; payments: number }[] {
  const first = years.at(-1)?.year;
  if (first === undefined) return [];
  const byYear = new Map(years.map((item) => [item.year, item]));
  const columns = [];
  for (let year = Math.max(first, currentYear - limit + 1); year <= currentYear; year += 1) {
    columns.push(byYear.get(year) ?? { year, per_share: "0", payments: 0 });
  }
  return columns;
}
