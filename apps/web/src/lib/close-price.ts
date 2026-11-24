/**
 * Sugestão do preço de fechamento no lançamento manual. O preço do dia dá consistência,
 * mas a pessoa pode ter comprado por outro valor: a sugestão só preenche o campo quando
 * ele está vazio ou ainda com a sugestão anterior; o que a pessoa digitou fica.
 */
import type { CurrencyCode } from "./format";

// Só códigos completos vão ao provedor (prefixos como "PETR" ou "VOO" ainda em real, não).
const PLAUSIBLE: Record<CurrencyCode, RegExp> = {
  BRL: /^[A-Z]{4}\d{1,2}F?$/,
  USD: /^[A-Z]{1,5}([.-][A-Z])?$/,
};

/** Ticker plausível para a moeda e data completa até hoje (AAAA-MM-DD). */
export function closeLookupReady(
  ticker: string,
  date: string,
  today: string,
  currency: CurrencyCode,
): boolean {
  return (
    PLAUSIBLE[currency].test(ticker.trim().toUpperCase()) &&
    /^\d{4}-\d{2}-\d{2}$/.test(date) &&
    date >= "2000-01-01" &&
    date <= today
  );
}

/** Uma busca por ativo, data e moeda: respostas e cliques valem só para a mesma chave. */
export function lookupKey(ticker: string, date: string, currency: CurrencyCode): string {
  return `${ticker.trim().toUpperCase()}|${date}|${currency}`;
}

/**
 * O que pôr no campo de preço quando chega uma sugestão.
 * @param current o que está no campo agora
 * @param lastFilled o que a própria sugestão pôs da última vez ("" se nunca)
 * @param suggestion o fechamento, já no formato do campo ("10,50")
 * @returns o novo valor, ou `null` para não mexer (a pessoa digitou outro preço)
 */
export function autofillPrice(
  current: string,
  lastFilled: string,
  suggestion: string,
): string | null {
  const untouched = current.trim() === "" || current === lastFilled;
  return untouched && current !== suggestion ? suggestion : null;
}

/** A sugestão deixou de valer (outro ativo, data ou moeda): limpa só o que ela pôs. */
export function clearAutofill(current: string, lastFilled: string): string | null {
  return lastFilled !== "" && current === lastFilled ? "" : null;
}
