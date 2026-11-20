/**
 * Exibição dos indicadores do mercado (dólar, Ibovespa...). São cotações públicas, não
 * valores da pessoa: o número só é convertido para formatar, nunca para conta.
 */
import type { MarketIndicator } from "./api";

const DIGITS: Record<MarketIndicator["kind"], { min: number; max: number }> = {
  currency: { min: 2, max: 4 },
  index: { min: 0, max: 0 },
  commodity: { min: 2, max: 2 },
  crypto: { min: 0, max: 0 },
};

/** "R$ 5,4321", "128.544 pts", "US$ 82,10"; sem cotação, "—". */
export function formatIndicator(item: MarketIndicator): string {
  if (item.value === null) return "—";
  const { min, max } = DIGITS[item.kind];
  const number = Number(item.value).toLocaleString("pt-BR", {
    minimumFractionDigits: min,
    maximumFractionDigits: max,
  });
  return item.unit === "pts" ? `${number} pts` : `${item.unit} ${number}`;
}
