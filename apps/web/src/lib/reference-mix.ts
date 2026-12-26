/**
 * Carteira de referência (ideia A10): uma mistura de índices, com os pesos que a pessoa
 * escolhe, para comparar com a carteira de verdade. Os pesos valem no começo do período e
 * depois cada parte anda sozinha (sem rebalancear). Índices em base 100, em inteiro.
 */
import type { ReturnsBenchmark, ReturnsPoint } from "./api";

export type MixKey = Exclude<ReturnsBenchmark, "portfolio">;
/** Pesos inteiros em %; os que faltam valem zero. */
export type Mix = Partial<Record<MixKey, number>>;

export const MIX_KEY = "carteira:reference-mix";
export const MIX_NAMES: [MixKey, string][] = [
  ["cdi", "CDI"],
  ["selic", "Selic"],
  ["ibovespa", "Ibovespa"],
  ["ifix", "IFIX"],
  ["sp500", "S&P 500"],
  ["ipca", "IPCA"],
  ["dollar", "Dólar"],
];

const DIGITS = 4;
const toUnits = (index: string) => {
  const [whole, fraction = ""] = index.split(".");
  return BigInt(whole + fraction.padEnd(DIGITS, "0").slice(0, DIGITS));
};
const fromUnits = (units: bigint) => {
  const text = units.toString().padStart(DIGITS + 1, "0");
  return `${text.slice(0, -DIGITS)}.${text.slice(-DIGITS)}`;
};

/** Só pesos inteiros que somam 100; outra coisa vira `null` (texto guardado ou digitado). */
export function readMix(text: string | null): Mix | null {
  try {
    const raw = JSON.parse(text ?? "null") as Record<string, unknown> | null;
    if (raw === null || typeof raw !== "object") return null;
    const mix: Mix = {};
    for (const [key] of MIX_NAMES) {
      const weight = raw[key] ?? 0;
      if (!Number.isInteger(weight) || (weight as number) < 0) return null;
      if (weight) mix[key] = weight as number;
    }
    return mixTotal(mix) === 100 ? mix : null;
  } catch {
    return null;
  }
}

export const mixTotal = (mix: Mix) =>
  Object.values(mix).reduce((total, weight) => total + weight, 0);

/** "40% CDI + 60% Ibovespa". */
export const mixText = (mix: Mix) =>
  MIX_NAMES.filter(([key]) => mix[key])
    .map(([key, name]) => `${mix[key]}% ${name}`)
    .join(" + ");

/**
 * O índice da mistura em cada ponto (base 100). Um índice sem dado no dia repete o último
 * (o IPCA sai com atraso); sem dado no começo do período, a mistura toda fica `null`.
 */
export function blend(points: ReturnsPoint[], mix: Mix): (string | null)[] {
  const parts = MIX_NAMES.filter(([key]) => mix[key]).map(([key]) => ({
    key,
    weight: BigInt(mix[key] as number),
    last: null as bigint | null,
  }));
  return points.map((point) => {
    let sum = BigInt(0);
    for (const part of parts) {
      const index = point[part.key];
      if (index !== null) part.last = toUnits(index);
      if (part.last === null) return null;
      sum += part.last * part.weight;
    }
    return parts.length === 0 ? null : fromUnits(sum / BigInt(100));
  });
}
