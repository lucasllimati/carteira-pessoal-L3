/**
 * Filtro e ordem da tabela única de Posições. A ordem compara as strings decimais da
 * API de forma exata (`compareDecimal`), nunca com `number`.
 */
import { compareDecimal } from "./analysis";
import type { CurrencySummary, CustomClass, Position } from "./api";
import { type ClassKey, type Classed, classKey, classOptions } from "./class-key";
import { sumMoney } from "./decimal";
import type { CurrencyCode } from "./format";

export type PositionFilter = {
  currency: CurrencyCode;
  assetClass: ClassKey | null;
  search: string;
};

/** Sem acento nem maiúscula: "itausa" acha "Itaúsa". */
const plain = (text: string) => text.normalize("NFD").replace(/\p{M}/gu, "").toLowerCase();

/** A busca (sem acento nem maiúscula) está dentro de algum dos textos; busca vazia casa tudo. */
export function matchesSearch(search: string, ...texts: (string | null | undefined)[]): boolean {
  const wanted = plain(search.trim());
  return wanted === "" || texts.some((text) => plain(text ?? "").includes(wanted));
}

export function filterPositions(positions: Position[], filter: PositionFilter): Position[] {
  return positions.filter(
    (p) =>
      p.currency === filter.currency &&
      (filter.assetClass === null || classKey(p) === filter.assetClass) &&
      matchesSearch(filter.search, p.ticker, p.name),
  );
}

/** Classes da moeda que têm ativos, na ordem de exibição, com quantos ativos cada. */
export function classCounts(
  positions: Position[],
  currency: CurrencyCode,
  custom: readonly CustomClass[] = [],
): { of: Classed; count: number }[] {
  return classOptions(currency, custom).flatMap((of) => {
    const count = positions.filter(
      (p) => p.currency === currency && classKey(p) === classKey(of),
    ).length;
    return count > 0 ? [{ of, count }] : [];
  });
}

export type SortKey =
  "value" | "ticker" | "result" | "total_return" | "day" | "vs_average" | "target_gap";

export const SORT_LABEL: Record<SortKey, string> = {
  value: "Maior valor atual",
  ticker: "Código (A–Z)",
  result: "Maior resultado (%)",
  total_return: "Maior resultado com proventos (%)",
  day: "Maior queda hoje",
  vs_average: "Mais abaixo do preço médio",
  target_gap: "Mais longe da meta (falta)",
};

/** Valor de cada critério e se o maior vem primeiro; `null` vai para o fim. */
const KEY: Record<SortKey, { pick: (p: Position) => string | null; descending: boolean }> = {
  value: { pick: (p) => p.market_value ?? p.total_cost, descending: true },
  ticker: { pick: () => null, descending: false },
  result: { pick: (p) => p.unrealized_pct, descending: true },
  total_return: { pick: (p) => p.total_return_pct, descending: true },
  day: { pick: (p) => p.day_change_pct, descending: false },
  vs_average: { pick: (p) => p.price_vs_average_pct, descending: false },
  target_gap: { pick: (p) => p.target_gap, descending: true },
};

export function sortPositions(positions: Position[], key: SortKey): Position[] {
  const { pick, descending } = KEY[key];
  return [...positions].sort((a, b) => {
    if (key === "ticker") return a.ticker.localeCompare(b.ticker);
    const x = pick(a);
    const y = pick(b);
    if (x === null || y === null) {
      return x === y ? a.ticker.localeCompare(b.ticker) : x === null ? 1 : -1;
    }
    const order = compareDecimal(x, y);
    return (descending ? -order : order) || a.ticker.localeCompare(b.ticker);
  });
}

export type PositionTotals = {
  /** Quanto foi aplicado (custo, com as taxas). */
  cost: string;
  /** Valor de mercado de quem tem cotação; o custo de quem não tem (como `current_value`). */
  value: string;
  /** Resultado só dos ativos com cotação; null quando nenhum tem. */
  result: string | null;
  /** Proventos recebidos dos ativos (todo o histórico). */
  income: string;
  withoutQuote: number;
};

/**
 * Totais das posições mostradas (já filtradas, numa moeda), somados em centavos. Com a lista
 * inteira, `whole` traz o resumo da carteira: em "Tudo", converter ativo por ativo dava centavos
 * de diferença para a Visão geral.
 */
export function positionTotals(
  positions: Position[],
  whole?: Pick<CurrencySummary, "total_cost" | "current_value" | "unrealized_profit">,
): PositionTotals {
  const quoted = positions.filter((p) => p.unrealized_profit !== null);
  return {
    cost: whole?.total_cost ?? sumMoney(positions.map((p) => p.total_cost)),
    value: whole?.current_value ?? sumMoney(positions.map((p) => p.market_value ?? p.total_cost)),
    result:
      whole?.unrealized_profit ??
      (quoted.length > 0 ? sumMoney(quoted.map((p) => p.unrealized_profit ?? "0.00")) : null),
    income: sumMoney(positions.map((p) => p.income_received)),
    withoutQuote: positions.filter((p) => p.market_value === null).length,
  };
}
