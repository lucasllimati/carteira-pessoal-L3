/**
 * Exposição ao dólar: quanto do patrimônio em reais está em investimentos em dólar (pela
 * PTAX de venda mais recente) e quanto mudaria se o dólar variasse. Contas em centavos
 * (`decimal.ts`); é só uma simulação, nunca uma previsão.
 */
import { convertMoney, fromCents, percentOf, ratio, sumMoney, toCents } from "./decimal";
import { parseDecimalInput } from "./forms";

export type DollarExposure = {
  /** O que está em dólar, em reais. */
  exposure: string;
  /** Patrimônio em reais mais o que está em dólar, em reais. */
  total: string;
  /** Parte do total em dólar, em % com uma casa; `null` sem patrimônio. */
  share: string | null;
};

export function dollarExposure(brl: string, usd: string, rate: string): DollarExposure {
  const exposure = convertMoney(usd, rate);
  const total = sumMoney([brl, exposure]);
  return { exposure, total, share: percentOf(exposure, total) };
}

/** "10", "-5,5" → variação em % com até 2 casas, de -90 a 200; texto inválido → `null`. */
export function parseVariation(text: string): { negative: boolean; pct: string } | null {
  const trimmed = text.trim();
  const negative = trimmed.startsWith("-");
  const pct = parseDecimalInput(negative ? trimmed.slice(1) : trimmed, 2);
  if (pct === null) return null;
  const cents = toCents(pct);
  if (cents > BigInt(negative ? 9000 : 20000)) return null;
  return { negative, pct };
}

/** Ganho (ou perda, negativo) em reais se o dólar variar `variation`%; `null` se inválido. */
export function dollarEffect(exposure: string, variation: string): string | null {
  const parsed = parseVariation(variation);
  if (parsed === null) return null;
  const fraction = ratio(parsed.pct, "100", 4);
  if (fraction === null) return null;
  const effect = convertMoney(exposure, fraction);
  return parsed.negative ? fromCents(-toCents(effect)) : effect;
}
