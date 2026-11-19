/**
 * Leitura dos números de balanceamento que vêm da API (strings decimais). Nada de
 * conta com `number`: só sinal e formato.
 */
import type { AssetClass, Position, TickerTarget } from "./api";
import { percentToHundredths } from "./classes";
import type { CurrencyCode } from "./format";

const ZERO = /^-?0+(?:\.0+)?$/;

function unsigned(value: string): string {
  return value.replace(/^-/, "");
}

export type CeilingStatus = { kind: "below" | "above" | "at"; pct: string };

/** Distância até o preço teto: positivo = abaixo do teto (dá para comprar). */
export function ceilingStatus(gapPct: string | null): CeilingStatus | null {
  if (gapPct === null) return null;
  if (ZERO.test(gapPct)) return { kind: "at", pct: unsigned(gapPct) };
  return { kind: gapPct.startsWith("-") ? "above" : "below", pct: unsigned(gapPct) };
}

export type TargetGap = { kind: "missing" | "above" | "on_target"; amount: string };

/** Diferença até a meta: positivo = falta comprar; negativo = passou da meta. */
export function targetGap(gap: string | null): TargetGap | null {
  if (gap === null) return null;
  if (ZERO.test(gap)) return { kind: "on_target", amount: unsigned(gap) };
  return { kind: gap.startsWith("-") ? "above" : "missing", amount: unsigned(gap) };
}

/**
 * Soma das metas por ativo de uma classe, em centésimos inteiros (10000 = 100%), ou
 * null sem metas. Depois que um ativo muda de classe, a soma pode ficar abaixo de 100%.
 */
export function tickerTargetsSum(
  targets: TickerTarget[],
  currency: CurrencyCode,
  assetClass: AssetClass,
): number | null {
  const mine = targets.filter((t) => t.currency === currency && t.asset_class === assetClass);
  if (mine.length === 0) return null;
  return mine.reduce((total, t) => total + (percentToHundredths(t.target_pct) ?? 0), 0);
}

export type TickerTargetRow = { ticker: string; value: string; held: boolean };

/** "60.00" → "60"; "33.50" → "33,5" (formato do campo). */
function toPercentField(value: string): string {
  return value.replace(/\.?0+$/, "").replace(".", ",");
}

/**
 * Linhas do formulário de metas por ativo de uma classe: os ativos que estão nela hoje
 * e os que só têm meta (vendidos, por exemplo), em ordem alfabética.
 */
export function tickerTargetRows(
  positions: Position[],
  targets: TickerTarget[],
  currency: CurrencyCode,
  assetClass: AssetClass,
): TickerTargetRow[] {
  const mine = targets.filter((t) => t.currency === currency && t.asset_class === assetClass);
  const held = positions.filter((p) => p.currency === currency && p.asset_class === assetClass);
  const tickers = new Set([...held.map((p) => p.ticker), ...mine.map((t) => t.ticker)]);
  return [...tickers].sort().map((ticker) => {
    const target = mine.find((t) => t.ticker === ticker);
    return {
      ticker,
      value: target ? toPercentField(target.target_pct) : "",
      held: held.some((p) => p.ticker === ticker),
    };
  });
}
