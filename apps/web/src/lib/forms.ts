/**
 * Leitura de números digitados nos formulários (padrão brasileiro ou com ponto).
 * Devolve string decimal para a API, sem passar por `number` (nada de float).
 */
const BR_NUMBER = /^\d{1,3}(?:\.\d{3})*(?:,\d+)?$|^\d+(?:,\d+)?$/;
const PLAIN_NUMBER = /^\d+(?:\.\d+)?$/;
const CURRENCY_PREFIX = /^(?:R\$|US\$)\s*/i;

/** "1.234,56" ou "1234.56" → "1234.56"; vazio, negativo ou casas demais → null. */
export function parseDecimalInput(text: string, maxDecimals: number): string | null {
  const value = text.trim().replace(CURRENCY_PREFIX, "");
  let normalized: string;
  if (BR_NUMBER.test(value)) normalized = value.replace(/\./g, "").replace(",", ".");
  else if (PLAIN_NUMBER.test(value)) normalized = value;
  else return null;
  const [, fraction = ""] = normalized.split(".");
  if (fraction.length > maxDecimals) return null;
  return normalized.replace(/^0+(?=\d)/, "");
}

/** Data de hoje (AAAA-MM-DD) no fuso do navegador, para o valor inicial dos campos. */
export function todayIso(now: Date = new Date()): string {
  const offset = now.getTimezoneOffset() * 60_000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 10);
}
