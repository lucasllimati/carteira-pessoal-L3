/**
 * Faixa de preço na tela Oportunidades: média, mínima e máxima dos fechamentos dos últimos
 * 30, 60, 90 e 120 dias, 6 e 12 meses, ao lado do preço médio (PM) e do preço teto. Funções puras: os
 * números vêm da API (`GET /portfolio/price-ranges`) e só são formatados e posicionados aqui.
 * A variação sobre a média é exata (inteiros), nunca por `number`; só a posição dos
 * marcadores na trilha usa `toChartNumber`, porque é desenho.
 */

import type { AssetPriceRanges, PriceWindow, PriceWindowGap } from "./api";
import { formatShare, toChartNumber } from "./format";

export const PERIODS = [30, 60, 90, 120, 180, 365] as const;
export type Period = (typeof PERIODS)[number];
export const DEFAULT_PERIOD: Period = 90;

/** "90 dias", "6 meses", "12 meses". */
export const periodName = (days: number): string =>
  days === 180 ? "6 meses" : days === 365 ? "12 meses" : `${days} dias`;

/** Os fechamentos do período, para o gráfico pequeno; vazio com um possível desdobramento. */
export function pointsOf(
  item: AssetPriceRanges,
  days: number,
  today: string,
): AssetPriceRanges["points"] {
  if (windowOf(item, days)?.unavailable === "possible_split") return [];
  const start = new Date(`${today}T00:00:00Z`);
  start.setUTCDate(start.getUTCDate() - days);
  const from = start.toISOString().slice(0, 10);
  return item.points.filter((point) => point.date >= from);
}

export function windowOf(item: AssetPriceRanges | undefined, days: number): PriceWindow | null {
  return item?.windows.find((window) => window.days === days) ?? null;
}

/** "Últimos 90 dias: média R$ 12,00, de R$ 10,00 a R$ 14,00." (null se a janela não tem número). */
export function rangeSentence(
  window: PriceWindow,
  money: (value: string) => string,
): string | null {
  if (window.unavailable !== null) return null;
  if (window.average === null || window.low === null || window.high === null) return null;
  return `Últimos ${periodName(window.days)}: média ${money(window.average)}, de ${money(window.low)} a ${money(window.high)}.`;
}

/** Por que a janela está sem número, em palavras da pessoa. */
export function unavailableText(reason: PriceWindowGap, days: number): string {
  switch (reason) {
    case "no_data":
      return `Sem fechamentos nos últimos ${periodName(days)}.`;
    case "short_history":
      return `O histórico guardado é mais curto que ${periodName(days)}.`;
    case "few_sessions":
      return `Faltam fechamentos no meio dos últimos ${periodName(days)}: faixa não mostrada.`;
    case "possible_split":
      return "Variação de 30% ou mais de um dia para o outro (possível desdobramento ou grupamento): faixa não mostrada.";
  }
}

const DECIMAL = /^(\d+)(?:\.(\d+))?$/;
const ZERO = BigInt(0);
const HUNDRED = BigInt(100);

function units(text: string, scale: number): bigint | null {
  const match = DECIMAL.exec(text.trim());
  if (!match) return null;
  const [, whole, fraction = ""] = match;
  return BigInt(whole + fraction.padEnd(scale, "0"));
}

/**
 * Variação de `value` sobre `base` em %, exata, com 2 casas e meio para cima em valor
 * absoluto ("-3.00"). Aceita preços com qualquer número de casas. `null` se a base não é
 * positiva ou algum dos dois não é número.
 */
export function percentFromBase(value: string, base: string): string | null {
  const scale = Math.max(fractionDigits(value), fractionDigits(base));
  const b = units(base, scale);
  const v = units(value, scale);
  if (b === null || v === null || b === ZERO) return null;
  const numerator = (v - b) * HUNDRED * HUNDRED;
  const negative = numerator < ZERO;
  const absolute = negative ? -numerator : numerator;
  const hundredths = (absolute * BigInt(2) + b) / (b * BigInt(2));
  const text = `${hundredths / HUNDRED}.${(hundredths % HUNDRED).toString().padStart(2, "0")}`;
  return negative && hundredths !== ZERO ? `-${text}` : text;
}

function fractionDigits(text: string): number {
  const match = DECIMAL.exec(text.trim());
  return match ? (match[2]?.length ?? 0) : 0;
}

/** "5,00% abaixo da média dos últimos 90 dias" (null sem média ou sem base válida). */
export function versusAverage(price: string, window: PriceWindow): string | null {
  if (window.average === null) return null;
  const pct = percentFromBase(price, window.average);
  if (pct === null) return null;
  if (pct === "0.00") return `na média dos últimos ${periodName(window.days)}`;
  const below = pct.startsWith("-");
  const size = formatShare(pct.replace("-", ""));
  return `${size} ${below ? "abaixo da" : "acima da"} média dos últimos ${periodName(window.days)}`;
}

export type TrackLayout = {
  /** Faixa mínima–máxima, em % da trilha. */
  band: { left: number; width: number };
  price: number;
  average: number;
  cost: number | null;
  ceiling: number | null;
};

const PAD = 0.06; // folga nas pontas: a faixa não encosta na borda

/**
 * Posição (0–100) de cada marcador numa escala comum que cabe a faixa, a cotação, a média,
 * o preço médio e o teto. Tudo igual (ou um ponto só) centraliza em vez de dividir por zero.
 */
export function trackLayout(input: {
  price: string;
  low: string;
  high: string;
  average: string;
  cost: string | null;
  ceiling: string | null;
}): TrackLayout {
  const price = toChartNumber(input.price);
  const low = toChartNumber(input.low);
  const high = toChartNumber(input.high);
  const average = toChartNumber(input.average);
  const cost = input.cost === null ? null : toChartNumber(input.cost);
  const ceiling = input.ceiling === null ? null : toChartNumber(input.ceiling);
  const all = [
    price,
    low,
    high,
    average,
    ...(cost === null ? [] : [cost]),
    ...(ceiling === null ? [] : [ceiling]),
  ];
  const min = Math.min(...all);
  const max = Math.max(...all);
  const span = max - min;
  if (span === 0) {
    return {
      band: { left: 50, width: 0 },
      price: 50,
      average: 50,
      cost: cost === null ? null : 50,
      ceiling: ceiling === null ? null : 50,
    };
  }
  const lo = min - span * PAD;
  const scale = span * (1 + 2 * PAD);
  const at = (value: number) => ((value - lo) / scale) * 100;
  return {
    band: { left: at(low), width: at(high) - at(low) },
    price: at(price),
    average: at(average),
    cost: cost === null ? null : at(cost),
    ceiling: ceiling === null ? null : at(ceiling),
  };
}
