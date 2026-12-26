/**
 * O que a Análise mostra depois dos filtros de classe e de busca por ativo. A classe também
 * filtra os gráficos (no servidor); a busca só recorta as listas e os totais feitos aqui,
 * porque os pesos e as metas vêm da carteira toda.
 */
import type { Position, WatchItem } from "./api";
import { type ClassKey, classKey } from "./class-key";
import type { CurrencyCode } from "./format";
import { matchesSearch } from "./positions";

export type AnalysisScope = {
  /** Da classe e da busca. */
  positions: Position[];
  /** Só da classe: a recomendação de compra precisa da classe inteira para somar as metas. */
  inClass: Position[];
  watch: WatchItem[];
  /** Há texto na busca. */
  searching: boolean;
  /** Buscando e nada da carteira nem do acompanhamento casa. */
  nothingFound: boolean;
};

export function analysisScope(
  positions: Position[],
  watch: WatchItem[],
  /** `currency` nula = as duas moedas. */
  filter: { currency: CurrencyCode | null; assetClass: ClassKey | null; search: string },
): AnalysisScope {
  const searching = filter.search.trim() !== "";
  const inCurrency = (item: { currency: CurrencyCode }) =>
    filter.currency === null || item.currency === filter.currency;
  const inClass = positions.filter(
    (p) => inCurrency(p) && (filter.assetClass === null || classKey(p) === filter.assetClass),
  );
  const held = inClass.filter((p) => matchesSearch(filter.search, p.ticker, p.name));
  const watched = watch.filter(
    (item) => inCurrency(item) && matchesSearch(filter.search, item.ticker),
  );
  return {
    positions: held,
    inClass,
    watch: watched,
    searching,
    nothingFound: searching && held.length === 0 && watched.length === 0,
  };
}
