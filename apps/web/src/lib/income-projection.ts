/**
 * A projeção dos proventos (ADR 0057) do jeito que as telas mostram: a mesma em "O que vem pela
 * frente" e no "Histórico mês a mês". A conta é da API; aqui só se soma, junta e explica.
 */
import type { IncomeCheckedMonth, IncomeOutlookAsset, IncomeOutlookMonth } from "./api";
import { fromCents, percentOf, subtractMoney, sumMoney, toCents } from "./decimal";
import { formatMonth } from "./format";

export type ProjectionMode = "normal" | "low";
export const NOTHING = "0.00";

type Certain = { recorded: string; estimated: string; announced: string };
/** O que já não depende de projeção: lançado, estimado (a data com passou) e anunciado. */
export const certainOf = (item: Certain) =>
  sumMoney([item.recorded, item.estimated, item.announced]);

/** Quanto do esperado ainda é só projeção. */
export function projectedPart(
  item: Certain & { expected: string; low: string },
  mode: ProjectionMode,
) {
  return subtractMoney(mode === "low" ? item.low : item.expected, certainOf(item));
}

export type AssetOutlook = {
  ticker: string;
  quantity: string;
  confirmed: string;
  announced: string;
  /** Só a parte que ainda é projeção. */
  projected: string;
  expected: string;
  low: string;
  eventual: string;
  /** Nos meses em que já há valor certo: quanto ele ficou acima ou abaixo da projeção. */
  against: { projected: string; certain: string; difference: string } | null;
  months: { month: string; asset: IncomeOutlookAsset }[];
};

/** Os meses somados por ativo, do que mais paga para o que menos paga. */
export function assetsOutlook(months: readonly IncomeOutlookMonth[]): AssetOutlook[] {
  const found = new Map<string, AssetOutlook["months"]>();
  for (const { month, assets } of months) {
    for (const asset of assets) {
      const same = found.get(asset.ticker);
      if (same) same.push({ month, asset });
      else found.set(asset.ticker, [{ month, asset }]);
    }
  }
  return [...found]
    .map(([ticker, items]) => {
      const sum = (pick: (asset: IncomeOutlookAsset) => string) =>
        sumMoney(items.map((item) => pick(item.asset)));
      const both = items.filter(
        ({ asset }) => certainOf(asset) !== NOTHING && asset.projected !== NOTHING,
      );
      const [projected, certain] = [
        sumMoney(both.map((item) => item.asset.projected)),
        sumMoney(both.map((item) => certainOf(item.asset))),
      ];
      return {
        ticker,
        quantity: items[0].asset.quantity,
        confirmed: sum((a) => sumMoney([a.recorded, a.estimated])),
        announced: sum((a) => a.announced),
        projected: sum((a) => projectedPart(a, "normal")),
        expected: sum((a) => a.expected),
        low: sum((a) => a.low),
        eventual: sum((a) => a.eventual),
        against:
          both.length === 0
            ? null
            : { projected, certain, difference: subtractMoney(certain, projected) },
        months: items,
      };
    })
    .sort((a, b) => {
      const diff =
        toCents(b.expected) - toCents(a.expected) || toCents(b.eventual) - toCents(a.eventual);
      return diff > BigInt(0) ? 1 : diff < BigInt(0) ? -1 : a.ticker.localeCompare(b.ticker);
    });
}

const yearBefore = (month: string) => `${Number(month.slice(0, 4)) - 1}${month.slice(4)}`;

/** Em palavras curtas, de onde saiu a projeção do ativo naquele mês; `null` se não houve. */
export function basisText(
  month: string,
  asset: IncomeOutlookAsset,
  mode: ProjectionMode,
): string | null {
  const paid = asset.per_share;
  if (paid === null) return null;
  const last = formatMonth(yearBefore(month));
  if (paid.basis === "eventual") return `só pagou neste mês em ${last}`;
  if (mode === "low" && paid.low_month !== null) {
    return `menor valor em 3 anos, de ${formatMonth(paid.low_month)}`;
  }
  if (paid.basis === "recent") return "valor do meio dos últimos 12 meses";
  if (Number(paid.eventual) > 0) return `o costume; em ${last} pagou mais, e o excesso é eventual`;
  return paid.basis === "once"
    ? `repete ${last}, o único ano que há para comparar`
    : `repete ${last}`;
}

export type CheckSummary = {
  projected: string;
  low: string;
  received: string;
  /** O recebido contra a projeção normal, em %. */
  difference: string | null;
};

/** Os meses já fechados somados: o que se projetava contra o que caiu. */
export function checkSummary(months: readonly IncomeCheckedMonth[]): CheckSummary | null {
  if (months.length === 0) return null;
  const [projected, low, received] = [
    sumMoney(months.map((m) => m.projected)),
    sumMoney(months.map((m) => m.low)),
    sumMoney(months.map((m) => m.received)),
  ];
  return { projected, low, received, difference: differencePct(received, projected) };
}

/** Quanto o valor ficou acima (+) ou abaixo (−) da projeção, em %; `null` sem projeção. */
export const differencePct = (value: string, projected: string) =>
  toCents(projected) > BigInt(0)
    ? percentOf(fromCents(toCents(value) - toCents(projected)), projected, 2)
    : null;
