/**
 * Risco e retorno de cada ativo (aba Risco): a oscilação do preço em um ano e a variação em 12
 * meses, da API (`price-trends`), com o que a pessoa tem nele. Percentuais em `number`; o
 * dinheiro fica em texto.
 */
import type { AssetPriceTrend, Position } from "./api";
import { positionValue } from "./weights";

export type RiskReturn = {
  position: Position;
  volatility: number;
  change: number;
  value: string;
};

const TRADING_DAYS = 252;
const MIN_DAILY = 60;

/** Só quem tem os dois números; os outros a tela conta à parte. */
export function riskReturn(positions: Position[], trends: AssetPriceTrend[]): RiskReturn[] {
  const byTicker = new Map(trends.map((t) => [t.ticker, t]));
  return positions.flatMap((position) => {
    const trend = byTicker.get(position.ticker);
    const change = trend?.changes.find((c) => c.days === 365)?.change_pct;
    if (!trend?.volatility_pct || change == null) return [];
    return [
      {
        position,
        volatility: Number(trend.volatility_pct),
        change: Number(change),
        value: positionValue(position),
      },
    ];
  });
}

/** Desvio-padrão da variação de cada dia, levado a um ano (raiz de 252), em %. */
export function yearlySpread(values: (string | null)[]): number | null {
  const known = values.filter((v): v is string => v !== null).map(Number);
  if (known.length <= MIN_DAILY) return null;
  const steps = known.slice(1).map((value, i) => value / known[i] - 1);
  const mean = steps.reduce((sum, s) => sum + s, 0) / steps.length;
  const variance = steps.reduce((sum, s) => sum + (s - mean) ** 2, 0) / (steps.length - 1);
  return Math.sqrt(variance * TRADING_DAYS) * 100;
}
