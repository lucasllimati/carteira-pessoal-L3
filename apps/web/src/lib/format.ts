/**
 * Formatação monetária centralizada. Nunca formate moeda inline nos componentes.
 * Valores chegam da API como string decimal (ex.: "1234.56") para não perder precisão.
 */
export type CurrencyCode = "BRL" | "USD";

const formatters: Record<CurrencyCode, Intl.NumberFormat> = {
  BRL: new Intl.NumberFormat("pt-BR", { style: "currency", currency: "BRL" }),
  USD: new Intl.NumberFormat("pt-BR", { style: "currency", currency: "USD" }),
};

export function formatMoney(amount: string, currency: CurrencyCode, hidden = false): string {
  if (hidden) return "•••••";
  return formatters[currency].format(Number(amount));
}
