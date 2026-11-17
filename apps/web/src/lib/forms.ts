/**
 * Leitura de números digitados nos formulários. Devolve string decimal para a API,
 * sem passar por `number` (nada de float).
 *
 * - Com vírgula: padrão brasileiro ("1.234,56"; pontos são milhar).
 * - Sem vírgula e um ponto só: decimal ("0.125", "10.5"), comum ao colar de corretoras
 *   do exterior. Exceção: "2.500" e "12.345" são ambíguos (milhar ou decimal?) e são
 *   recusados, pedindo a vírgula, em vez de adivinhar.
 * - Sem vírgula e vários pontos: milhar ("1.234.567").
 */
const WITH_COMMA = /^(?:\d{1,3}(?:\.\d{3})+|\d+),\d+$|^\d{1,3}(?:\.\d{3})+$|^\d+(?:,\d+)?$/;
const SINGLE_DOT = /^\d+\.\d+$/;
const AMBIGUOUS = /^[1-9]\d{0,2}\.\d{3}$/;
const THOUSANDS = /^\d{1,3}(?:\.\d{3}){2,}$/;
const CURRENCY_PREFIX = /^(?:R\$|US\$)\s*/i;

/** Dica para mensagens de erro dos campos numéricos. */
export const DECIMAL_HINT = "use vírgula para os centavos, como 10,50";

export function parseDecimalInput(text: string, maxDecimals: number): string | null {
  const value = text.trim().replace(CURRENCY_PREFIX, "");
  let normalized: string;
  if (value.includes(",")) {
    if (!WITH_COMMA.test(value)) return null;
    normalized = value.replace(/\./g, "").replace(",", ".");
  } else if (/^\d+$/.test(value)) {
    normalized = value;
  } else if (THOUSANDS.test(value)) {
    normalized = value.replace(/\./g, "");
  } else if (SINGLE_DOT.test(value) && !AMBIGUOUS.test(value)) {
    normalized = value;
  } else {
    return null;
  }
  const [, fraction = ""] = normalized.split(".");
  if (fraction.length > maxDecimals) return null;
  return normalized.replace(/^0+(?=\d)/, "");
}

/** Data de hoje (AAAA-MM-DD) no fuso do navegador, para o valor inicial dos campos. */
export function todayIso(now: Date = new Date()): string {
  const offset = now.getTimezoneOffset() * 60_000;
  return new Date(now.getTime() - offset).toISOString().slice(0, 10);
}
