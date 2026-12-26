/**
 * Leitura dos números de balanceamento que vêm da API (strings decimais). Nada de
 * conta com `number`: só sinal e formato.
 */
import type { Position, TickerTarget } from "./api";
import { type ClassKey, classKey } from "./class-key";
import { formatHundredths, percentToHundredths, splitHundredths } from "./classes";
import type { CurrencyCode } from "./format";
import { toCents } from "./decimal";
import { count, pick } from "./plural";
import { positionValue } from "./weights";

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
  assetClass: ClassKey,
): number | null {
  const mine = targets.filter((t) => t.currency === currency && classKey(t) === assetClass);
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
  assetClass: ClassKey,
): TickerTargetRow[] {
  const mine = targets.filter((t) => t.currency === currency && classKey(t) === assetClass);
  const held = positions.filter((p) => p.currency === currency && classKey(p) === assetClass);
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

/** Como o botão reparte as metas: por igual, ou pelo peso que cada ativo tem hoje. */
export type DistributionMode = "equal" | "weight";

/** Metas sugeridas (ticker → valor do campo, vazio = sem meta) e quantos ativos ficaram com meta. */
export type Distribution = { values: Record<string, string>; count: number };

// Sem literais BigInt (como 0n): o alvo do TypeScript do projeto é anterior ao ES2020.
const NO_WEIGHT = BigInt(0);
const ONE_WEIGHT = BigInt(1);

/** Valor de uma posição para ponderar, em centavos: o de mercado, ou o aplicado sem cotação. */
function positionWeight(position: Position | undefined): bigint {
  if (!position) return NO_WEIGHT;
  try {
    return toCents(positionValue(position));
  } catch {
    return NO_WEIGHT; // valor ilegível pesa zero em vez de quebrar a tela
  }
}

/**
 * Distribui 100% entre os ativos do formulário de metas, sem gravar nada (quem chama põe o
 * resultado nos campos e a pessoa confere antes de salvar). "equal" divide por igual entre os
 * ativos que estão na carteira (ou entre todas as linhas, quando nenhum está); "weight" segue o
 * valor de cada posição hoje. Quem fica sem parte (sem posição, ou menos de 0,01%) volta vazio.
 * `null` quando não há o que repartir.
 */
export function autoDistribute(
  rows: TickerTargetRow[],
  positions: Position[],
  currency: CurrencyCode,
  assetClass: ClassKey,
  mode: DistributionMode,
): Distribution | null {
  const held = rows.some((row) => row.held);
  const here = new Map(
    positions
      .filter((p) => p.currency === currency && classKey(p) === assetClass)
      .map((p) => [p.ticker, p] as const),
  );
  const weights = rows.map((row) => {
    if (mode === "weight") return row.held ? positionWeight(here.get(row.ticker)) : NO_WEIGHT;
    return row.held || !held ? ONE_WEIGHT : NO_WEIGHT;
  });
  const shares = splitHundredths(weights);
  if (shares === null) return null;
  const values = Object.fromEntries(
    rows.map((row, index) => {
      const share = shares[index] ?? 0;
      return [row.ticker, share === 0 ? "" : formatHundredths(share)];
    }),
  );
  return { values, count: shares.filter((share) => share > 0).length };
}

const NOTE_END = "Confira e clique em “Salvar metas”.";

/** "B", "B e C", "B, C e D", "B, C, D e mais 2": até três nomes e a conta do resto. */
function nameList(names: string[]): string {
  if (names.length <= 3)
    return names.length < 2 ? names.join("") : `${names.slice(0, -1).join(", ")} e ${names.at(-1)}`;
  return `${names.slice(0, 3).join(", ")} e mais ${names.length - 3}`;
}

/** O aviso depois de distribuir: o que foi feito, quem ficou sem meta e que nada foi salvo ainda. */
export function distributionNote(mode: DistributionMode, result: Distribution): string {
  const lead =
    mode === "equal"
      ? `Dividido por igual entre ${count(result.count, "ativo")}.`
      : "Metas pelo valor atual de cada ativo (sem cotação, o valor aplicado).";
  const left = Object.entries(result.values)
    .filter(([, text]) => text === "")
    .map(([ticker]) => ticker);
  const reason = mode === "equal" ? "sem posição" : "sem posição ou valor muito pequeno";
  const without =
    left.length > 0
      ? ` ${pick(left.length, "Ficou", "Ficaram")} sem meta: ${nameList(left)} (${reason}).`
      : "";
  return `${lead}${without} ${NOTE_END}`;
}
