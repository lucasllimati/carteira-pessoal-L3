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

/** String decimal de dinheiro (até 2 casas) → centavos. */
export function toCents(value: string): bigint {
  const match = MONEY.exec(value.trim());
  if (!match) throw new Error(`Valor monetário inválido: ${value}`);
  const [, sign, whole, fraction = ""] = match;
  const cents = BigInt(whole) * HUNDRED + BigInt(fraction.padEnd(2, "0"));
  return sign === "-" ? -cents : cents;
}

/** Centavos → string decimal com 2 casas. */
export function fromCents(cents: bigint): string {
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

/**
 * `numerator / denominator` (inteiros), arredondado meio para o par (ROUND_HALF_EVEN,
 * o padrão da regra money-and-dates e o mesmo da API), com o sinal certo.
 */
function roundedDivide(numerator: bigint, denominator: bigint): bigint {
  const negative = numerator < ZERO !== denominator < ZERO;
  const n = numerator < ZERO ? -numerator : numerator;
  const d = denominator < ZERO ? -denominator : denominator;
  let q = n / d;
  const twice = (n % d) * BigInt(2);
  if (twice > d || (twice === d && q % BigInt(2) === BigInt(1))) q += BigInt(1);
  return negative ? -q : q;
}

function withPlaces(scaled: bigint, places: number): string {
  if (places === 0) return scaled.toString();
  const negative = scaled < ZERO;
  const digits = (negative ? -scaled : scaled).toString().padStart(places + 1, "0");
  const text = `${digits.slice(0, -places)}.${digits.slice(-places)}`;
  return negative ? `-${text}` : text;
}

/** `a ÷ b` exato com `places` casas (ex.: meses de reserva); `null` quando `b` é zero. */
export function ratio(a: string, b: string, places: number): string | null {
  const whole = toCents(b);
  if (whole === ZERO) return null;
  return withPlaces(roundedDivide(toCents(a) * BigInt(10) ** BigInt(places), whole), places);
}

/**
 * Percentual com sinal e `places` casas (`"68.3"`); `null` quando o todo é zero. Onde a
 * tela mostra duas casas (`formatPercent`), peça duas: com uma só, 0,04% virava 0,00%.
 */
export function percentOf(part: string, whole: string, places = 1): string | null {
  const total = toCents(whole);
  if (total === ZERO) return null;
  const scale = HUNDRED * BigInt(10) ** BigInt(places);
  return withPlaces(roundedDivide(toCents(part) * scale, total), places);
}

/**
 * `valor × centésimos de %` em centavos, meio para o par (ROUND_HALF_EVEN, o padrão da
 * regra money-and-dates e o mesmo da API): 5% de R$ 10,50 = R$ 0,52 (0,525 vai para o par).
 */
export function percentOfMoney(value: string, hundredths: number): string {
  return fromCents(roundedDivide(toCents(value) * BigInt(hundredths), BigInt(10000)));
}

/** Dinheiro dividido por uma contagem (média por mês), em centavos. */
export function divideMoney(value: string, count: number): string {
  return fromCents(roundedDivide(toCents(value), BigInt(count)));
}

const RATE_TEXT = /^(\d+)(?:\.(\d{1,8}))?$/;

/** A cotação está num formato que `convertMoney` aceita. */
export function isRate(value: string): boolean {
  return RATE_TEXT.test(value.trim());
}

/** Dinheiro em outra moeda × cotação (string decimal), em centavos, meio para o par. */
export function convertMoney(value: string, rate: string): string {
  const match = RATE_TEXT.exec(rate.trim());
  if (!match) throw new Error(`Cotação inválida: ${rate}`);
  const [, whole, fraction = ""] = match;
  const scale = BigInt(10) ** BigInt(fraction.length);
  return fromCents(roundedDivide(toCents(value) * BigInt(whole + fraction), scale));
}

/**
 * Preço por unidade (qualquer número de casas) × cotação, em centavos, meio para o par. Só
 * para mostrar: total nenhum sai daqui.
 */
export function convertPrice(price: string, rate: string, decimals = 2): string {
  const [a, b] = [/^(\d+)(?:\.(\d+))?$/.exec(price.trim()), RATE_TEXT.exec(rate.trim())];
  if (!a || !b) throw new Error(`Preço ou cotação inválida: ${price} × ${rate}`);
  const units = BigInt(a[1] + (a[2] ?? "")) * BigInt(b[1] + (b[2] ?? ""));
  const places = (a[2]?.length ?? 0) + (b[2]?.length ?? 0);
  const scale = BigInt(10) ** BigInt(decimals);
  return withPlaces(roundedDivide(units * scale, BigInt(10) ** BigInt(places)), decimals);
}
