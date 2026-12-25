/** Preço teto pelo método Bazin com a taxa que a pessoa escolher. Conta exata, sem `number`. */
import { fromCents } from "./decimal";
import { parseDecimalInput } from "./forms";

/** A taxa do método original, a mesma da sugestão da API. */
export const DEFAULT_YIELD = "6";

const DECIMAL = /^(\d+)(?:\.(\d+))?$/;
const PLACES = 8;
const TWO = BigInt(2);

function scaled(value: string): bigint | null {
  const match = DECIMAL.exec(value.trim());
  if (!match) return null;
  const [, whole, fraction = ""] = match;
  return BigInt(whole + fraction.slice(0, PLACES).padEnd(PLACES, "0"));
}

/**
 * Proventos por cota ÷ taxa, em centavos (meio para o par, como a API). `typed` é o texto do
 * campo ("6", "7,5"); `null` com taxa vazia, zero ou acima de 100%.
 */
export function ceilingFor(perShare: string, typed: string): string | null {
  const rate = parseDecimalInput(typed, 4);
  const dividend = scaled(perShare);
  const divisor = rate === null ? null : scaled(rate);
  const full = BigInt(100) * BigInt(10) ** BigInt(PLACES);
  if (dividend === null || divisor === null || divisor <= BigInt(0) || divisor > full) return null;
  // teto = provento ÷ (taxa ÷ 100); mais 100 para sair em centavos.
  const numerator = dividend * BigInt(10000);
  let cents = numerator / divisor;
  const rest = (numerator % divisor) * TWO;
  if (rest > divisor || (rest === divisor && cents % TWO === BigInt(1))) cents += BigInt(1);
  return cents === BigInt(0) ? null : fromCents(cents);
}

/** De quantos meses são os proventos; `null` com o ano inteiro ou sem a informação. */
export function shortBasis(months: number | null): string | null {
  if (months === null || months >= 12) return null;
  const held = months === 0 ? "menos de 1 mês" : months === 1 ? "1 mês" : `${months} meses`;
  return `Baseado em ${held}: você ainda não tem o ativo há um ano, então o teto sai mais baixo do que deveria.`;
}
