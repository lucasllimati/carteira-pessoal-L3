/**
 * Simulador (plano 2026-11-30, fase 4): "aportando R$ X por mês, quando chego a R$ Y?".
 * Dinheiro em centavos com `BigInt` (regra money-and-dates), juros do mês arredondados
 * meio para o par; só a taxa anual → mensal passa por `number`, arredondada a 8 casas
 * (é parâmetro, não dinheiro). Uma estimativa: rendimento constante, sem imposto nem
 * inflação.
 */
import { fromCents, toCents } from "./decimal";

const ZERO = BigInt(0);
const ONE = BigInt(1);
const TWO = BigInt(2);
const RATE_SCALE = BigInt(10) ** BigInt(10); // % com 8 casas → fração com 10

function rateUnits(pct: string): bigint {
  // "0.94887929" (%) → 94887929 (em 10^-10 da unidade)
  const [whole, fraction = ""] = pct.replace("-", "").split(".");
  const units =
    BigInt(whole || "0") * BigInt(10) ** BigInt(8) + BigInt(fraction.padEnd(8, "0").slice(0, 8));
  return pct.startsWith("-") ? -units : units;
}

/** Juros de `cents` à taxa, arredondados meio para o par. */
function interest(cents: bigint, units: bigint): bigint {
  const numerator = cents * units;
  const negative = numerator < ZERO;
  const n = negative ? -numerator : numerator;
  let q = n / RATE_SCALE;
  const twice = (n % RATE_SCALE) * TWO;
  if (twice > RATE_SCALE || (twice === RATE_SCALE && q % TWO === ONE)) q += ONE;
  return negative ? -q : q;
}

/** Taxa mensal equivalente (% com 8 casas) a uma anual em %. */
export function monthlyRate(yearlyPct: string): string {
  const yearly = Number(yearlyPct.replace(",", "."));
  if (!Number.isFinite(yearly) || yearly <= -100) return "0.00000000";
  return ((Math.pow(1 + yearly / 100, 1 / 12) - 1) * 100).toFixed(8);
}

export type SimulationPoint = { month: number; balance: string; contributed: string };

export function simulate(input: {
  start: string;
  monthly: string;
  monthlyRatePct: string;
  target: string | null;
  months: number;
}): { points: SimulationPoint[]; reachedAt: number | null } {
  const units = rateUnits(input.monthlyRatePct);
  const monthly = toCents(input.monthly);
  const target = input.target === null ? null : toCents(input.target);
  let balance = toCents(input.start);
  let contributed = balance;
  const points: SimulationPoint[] = [
    { month: 0, balance: fromCents(balance), contributed: fromCents(contributed) },
  ];
  let reachedAt: number | null = target !== null && balance >= target ? 0 : null;
  for (let month = 1; month <= input.months && reachedAt === null; month += 1) {
    balance += interest(balance, units) + monthly;
    contributed += monthly;
    points.push({ month, balance: fromCents(balance), contributed: fromCents(contributed) });
    if (target !== null && balance >= target) reachedAt = month;
  }
  return { points, reachedAt };
}
