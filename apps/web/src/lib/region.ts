/**
 * Brasil e exterior: quanto da carteira está em cada lado e quanto falta ou sobra para a
 * meta da pessoa. Exterior é a região do cadastro (a escolhida pela pessoa ou a automática:
 * em dólar, BDR, stock, REIT ou ETF do exterior), a mesma de "Nacional × internacional" na
 * Distribuição (`regionAmounts`). A moeda é outra pergunta: a exposição ao dólar
 * (`dollar-exposure.ts`). Contas em centavos (`decimal.ts`).
 */
import { compareDecimal } from "./analysis";
import {
  convertMoney,
  isRate,
  percentOf,
  ratio,
  subtractMoney,
  sumMoney,
  toCents,
} from "./decimal";
import type { RegionId } from "./distribution";
import { parseDecimalInput } from "./forms";
import { targetGap, type TargetGap } from "./rebalance";

export type RegionSplit = {
  /** Em reais. */
  exterior: string;
  brasil: string;
  exteriorPct: string;
  brasilPct: string;
  /** Distância da meta no exterior, com o total de hoje; `null` sem meta. */
  gap: TargetGap | null;
};

/** `null` sem patrimônio, ou com dólar e sem cotação para converter. */
export function regionSplit(
  brl: Record<RegionId, string>,
  usd: Record<RegionId, string>,
  rate: string | null,
  target: string | null,
): RegionSplit | null {
  const noDollars = toCents(sumMoney([usd.nacional, usd.internacional])) === BigInt(0);
  const usable = rate !== null && isRate(rate) ? rate : noDollars ? "1" : null;
  if (usable === null) return null;
  const side = (region: RegionId) => sumMoney([brl[region], convertMoney(usd[region], usable)]);
  const exterior = side("internacional");
  const brasil = side("nacional");
  const total = sumMoney([exterior, brasil]);
  const exteriorPct = percentOf(exterior, total, 2);
  if (exteriorPct === null) return null;
  const fraction = target === null ? null : ratio(target, "100", 4);
  return {
    exterior,
    brasil,
    exteriorPct,
    brasilPct: subtractMoney("100.00", exteriorPct),
    gap:
      fraction === null ? null : targetGap(subtractMoney(convertMoney(total, fraction), exterior)),
  };
}

/** "30" → `{ value: "30" }`; vazio → `{ value: null }` (sem meta); fora de 0 a 100 → `null`. */
export function parseRegionTarget(text: string): { value: string | null } | null {
  if (text.trim() === "") return { value: null };
  const value = parseDecimalInput(text, 2);
  if (value === null || value.startsWith("-") || compareDecimal(value, "100") > 0) return null;
  return { value };
}
