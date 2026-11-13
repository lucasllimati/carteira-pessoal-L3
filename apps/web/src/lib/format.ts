/**
 * Formatação centralizada. Nunca formate moeda inline nos componentes.
 * Valores chegam da API como string decimal (ex.: "1234.56") para não perder precisão;
 * a conversão para number acontece só aqui, para exibir.
 */
export type CurrencyCode = "BRL" | "USD";

const HIDDEN = "•••••";

const formatters: Record<CurrencyCode, Intl.NumberFormat> = {
  BRL: new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }),
  USD: new Intl.NumberFormat("pt-BR", { style: "currency", currency: "USD" }),
};

const quantityFormatter = new Intl.NumberFormat("pt-BR", { maximumFractionDigits: 8 });
const dateFormatter = new Intl.DateTimeFormat("pt-BR", { timeZone: "UTC" });

export function formatMoney(amount: string, currency: CurrencyCode, hidden = false): string {
  if (hidden) return HIDDEN;
  return formatters[currency].format(Number(amount));
}

export function formatQuantity(quantity: string, hidden = false): string {
  if (hidden) return HIDDEN;
  return quantityFormatter.format(Number(quantity));
}

/** "2026-01-15" → "15/01/2026" (data de negócio, sem fuso). */
export function formatDate(isoDate: string): string {
  return dateFormatter.format(new Date(`${isoDate}T00:00:00Z`));
}

const percentFormatter = new Intl.NumberFormat("pt-BR", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
  signDisplay: "exceptZero",
});

/** "20" → "+20,00%"; recebe o percentual já multiplicado por 100 (vem da API). */
export function formatPercent(value: string, hidden = false): string {
  if (hidden) return HIDDEN;
  return `${percentFormatter.format(Number(value))}%`;
}

export function isNegative(amount: string): boolean {
  return amount.trim().startsWith("-") && Number(amount) !== 0;
}
