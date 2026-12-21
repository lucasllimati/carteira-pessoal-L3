/**
 * Rendimento normal e de subscrição na análise de proventos (ADR 0029): o recibo ou direito
 * (KNRI13) conta com o fundo (KNRI11) nos totais, e aqui ele aparece à parte: quanto foi de
 * cada origem no período e quais códigos dá para filtrar. As contas vêm da API.
 */
import type { IncomeAnalysis } from "./api";
import type { CurrencyCode } from "./format";

type Codes = IncomeAnalysis["available_codes"];

const ORIGIN_LABEL: Record<string, string> = {
  main: "Rendimento normal",
  subscription: "Subscrição",
};

export const originLabel = (key: string) => ORIGIN_LABEL[key] ?? key;

/** Algum código conta com outro (recibo ou direito de subscrição agrupado)? */
export const hasSubscriptionCodes = (codes: Codes) => codes.some((o) => o.code !== o.main);

/**
 * Os códigos para filtrar: a família de cada ativo escolhido (e de cada código já escolhido,
 * para o botão não sumir), só onde o grupo tem mais de um código. O principal vem primeiro.
 */
export function codeChoices(codes: Codes, tickers: string[], chosen: string[]): string[] {
  const mains = new Set([
    ...tickers,
    ...chosen.map((code) => codes.find((o) => o.code === code)?.main ?? code),
  ]);
  const family = codes.filter((o) => mains.has(o.main));
  const size = new Map<string, number>();
  for (const o of family) size.set(o.main, (size.get(o.main) ?? 0) + 1);
  return family
    .filter((o) => (size.get(o.main) ?? 0) > 1)
    .sort((a, b) =>
      a.main === b.main
        ? Number(b.code === b.main) - Number(a.code === a.main) || (a.code < b.code ? -1 : 1)
        : a.main < b.main
          ? -1
          : 1,
    )
    .map((o) => o.code);
}

export type OriginSummary = {
  normal: { total: string; share: string };
  subscription: { total: string; share: string };
  /** Os códigos de subscrição que pagaram no período. */
  codes: string[];
};

/** O período dividido em normal e subscrição; `null` quando nada veio de subscrição. */
export function originSummary(
  data: Pick<IncomeAnalysis, "by_origin" | "by_code" | "available_codes">,
  currency: CurrencyCode,
): OriginSummary | null {
  const of = (key: string) =>
    data.by_origin.find((g) => g.currency === currency && g.key === key) ?? null;
  const subscription = of("subscription");
  if (!subscription) return null;
  const normal = of("main");
  const subscriptionCodes = new Set(
    data.available_codes.filter((o) => o.code !== o.main).map((o) => o.code),
  );
  return {
    normal: { total: normal?.total ?? "0.00", share: normal?.share_pct ?? "0.00" },
    subscription: { total: subscription.total, share: subscription.share_pct },
    codes: data.by_code
      .filter((g) => g.currency === currency && subscriptionCodes.has(g.key))
      .map((g) => g.key)
      .sort(),
  };
}
