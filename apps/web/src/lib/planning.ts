/**
 * Taxas e textos do simulador: taxa anual → mensal, rendimento acima da inflação, juros
 * do mês em centavos com `BigInt` (meio para o par) e as premissas de partida. O motor
 * está em `scenario.ts`. Só as taxas passam por `number`, arredondadas a 8 casas.
 */
import { fromCents, toCents } from "./decimal";

const ZERO = BigInt(0);
const ONE = BigInt(1);
const TWO = BigInt(2);
const RATE_SCALE = BigInt(10) ** BigInt(10); // % com 8 casas → fração com 10

export function rateUnits(pct: string): bigint {
  // "0.94887929" (%) → 94887929 (em 10^-10 da unidade)
  const [whole, fraction = ""] = pct.replace("-", "").split(".");
  const units =
    BigInt(whole || "0") * BigInt(10) ** BigInt(8) + BigInt(fraction.padEnd(8, "0").slice(0, 8));
  return pct.startsWith("-") ? -units : units;
}

/** Juros de `cents` à taxa, arredondados meio para o par. */
export function interest(cents: bigint, units: bigint): bigint {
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

/** Rentabilidade ao ano acima da inflação: (1 + r) ÷ (1 + i) − 1, em % com 8 casas. */
export function realYearlyRate(yearlyPct: string, inflationPct: string): string {
  const rate = Number(yearlyPct) / 100;
  const inflation = Number(inflationPct) / 100;
  return (((1 + rate) / (1 + inflation) - 1) * 100).toFixed(8);
}

/**
 * Patrimônio cujo rendimento de um mês paga a renda desejada sem consumir o principal.
 * Arredonda para cima; sem rendimento positivo, não existe (`null`).
 */
export function targetForIncome(monthlyIncome: string, monthlyRatePct: string): string | null {
  const units = rateUnits(monthlyRatePct);
  if (units <= ZERO) return null;
  const numerator = toCents(monthlyIncome) * RATE_SCALE;
  return fromCents((numerator + units - ONE) / units);
}

/** "1 ano e 2 meses" (0 meses: "agora"). */
export function duration(months: number): string {
  const years = Math.floor(months / 12);
  const rest = months % 12;
  const parts = [
    years ? `${years} ${years === 1 ? "ano" : "anos"}` : "",
    rest ? `${rest} ${rest === 1 ? "mês" : "meses"}` : "",
  ].filter(Boolean);
  return parts.length ? parts.join(" e ") : "agora";
}

/** O que o simulador usa de partida: CDI e IPCA do Banco Central (`GET /market/premises`). */
export type SimulatorPremises = {
  cdi_annual_pct: string | null;
  ipca_12m_pct: string | null;
  ipca_until: string | null;
};

/**
 * Rentabilidade e inflação de partida do simulador e de onde vieram (a tela diz isso):
 * `market` = CDI e IPCA (valores de hoje); `cdi` = só o CDI, inflação 0 (nominal; o IPCA
 * pode faltar quando o Banco Central não responde); `example` = 10% e 0%, só exemplos.
 */
export function simulatorRates(premises: SimulatorPremises | null): {
  yearly: string;
  inflation: string;
  source: "market" | "cdi" | "example";
  ipcaUntil: string | null;
} {
  const cdi = premises?.cdi_annual_pct ?? null;
  const ipca = premises?.ipca_12m_pct ?? null;
  return {
    yearly: cdi === null ? "10" : cdi.replace(".", ","),
    inflation: ipca === null ? "0" : ipca.replace(".", ","),
    source: cdi === null ? "example" : ipca === null ? "cdi" : "market",
    ipcaUntil: ipca === null ? null : (premises?.ipca_until ?? null),
  };
}
