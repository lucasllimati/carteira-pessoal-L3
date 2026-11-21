/**
 * Soma exata de valores em dinheiro que chegam da API como string decimal com até 2
 * casas ("1234.5", "-10.25"). Conta em centavos inteiros (`BigInt`), nunca em `number`,
 * e devolve string no mesmo formato, pronta para `formatMoney`.
 */
const MONEY = /^(-?)(\d+)(?:\.(\d{1,2}))?$/;
// Sem literais BigInt (como 0n): o alvo do TypeScript do projeto é anterior ao ES2020.
const ZERO = BigInt(0);
const HUNDRED = BigInt(100);
const THOUSAND = BigInt(1000);

function toCents(value: string): bigint {
  const match = MONEY.exec(value.trim());
  if (!match) throw new Error(`Valor monetário inválido: ${value}`);
  const [, sign, whole, fraction = ""] = match;
  const cents = BigInt(whole) * HUNDRED + BigInt(fraction.padEnd(2, "0"));
  return sign === "-" ? -cents : cents;
}

function fromCents(cents: bigint): string {
  const negative = cents < ZERO;
  const absolute = negative ? -cents : cents;
  const whole = absolute / HUNDRED;
  const fraction = (absolute % HUNDRED).toString().padStart(2, "0");
  return `${negative ? "-" : ""}${whole}.${fraction}`;
}

export function sumMoney(values: string[]): string {
  return fromCents(values.reduce((total, value) => total + toCents(value), ZERO));
}

/** `a − b` exato, em centavos. */
export function subtractMoney(a: string, b: string): string {
  return fromCents(toCents(a) - toCents(b));
}

/** Percentual (0–100, uma casa) de `part` sobre `whole`, para barras de progresso. */
export function progressPercent(part: string, whole: string): number {
  const total = toCents(whole);
  if (total <= ZERO) return 0;
  const ratio = (toCents(part) * THOUSAND) / total;
  const clamped = ratio < ZERO ? ZERO : ratio > THOUSAND ? THOUSAND : ratio;
  return Number(clamped) / 10;
}
