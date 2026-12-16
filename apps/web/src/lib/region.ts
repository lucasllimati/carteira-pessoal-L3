/**
 * Brasil e exterior: quanto da carteira está em investimentos em dólar (o "exterior", a
 * mesma definição da exposição ao dólar) e quanto falta ou sobra para a meta da pessoa.
 * BDRs e ETFs internacionais comprados em reais na B3 contam como Brasil. Contas em
 * centavos (`decimal.ts`).
 */
import { compareDecimal } from "./analysis";
import { convertMoney, isRate, percentOf, ratio, subtractMoney, toCents } from "./decimal";
import { dollarExposure } from "./dollar-exposure";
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
  brl: string,
  usd: string,
  rate: string | null,
  target: string | null,
): RegionSplit | null {
  const noDollars = toCents(usd) === BigInt(0);
  const usable = rate !== null && isRate(rate) ? rate : noDollars ? "1" : null;
  if (usable === null) return null;
  const { exposure, total } = dollarExposure(brl, usd, usable);
  const exteriorPct = percentOf(exposure, total, 2);
  if (exteriorPct === null) return null;
  const fraction = target === null ? null : ratio(target, "100", 4);
  return {
    exterior: exposure,
    brasil: brl,
    exteriorPct,
    brasilPct: subtractMoney("100.00", exteriorPct),
    gap:
      fraction === null ? null : targetGap(subtractMoney(convertMoney(total, fraction), exposure)),
  };
}

/** "30" → `{ value: "30" }`; vazio → `{ value: null }` (sem meta); fora de 0 a 100 → `null`. */
export function parseRegionTarget(text: string): { value: string | null } | null {
  if (text.trim() === "") return { value: null };
  const value = parseDecimalInput(text, 2);
  if (value === null || value.startsWith("-") || compareDecimal(value, "100") > 0) return null;
  return { value };
}
