/** Busca do topo: além das telas, os ativos da carteira e os lançamentos dos últimos dois anos. */
import * as api from "./api";
import { entryOf } from "./entry-name";
import { matchesSearch } from "./positions";
import { whenFree } from "./when-free";

export const MIN_QUERY = 3;
const MAX_EACH = 6;

export type SearchBase = { assets: api.Position[]; entries: api.FinanceTransaction[] };

/** Lida uma vez por abertura; uma parte que falha não esconde a outra. */
export async function loadSearchBase(today: string): Promise<SearchBase> {
  const year = Number(today.slice(0, 4));
  const assets = await whenFree(() => api.getPortfolio(false)).then(
    (found) => found.positions,
    () => [],
  );
  const entries: api.FinanceTransaction[] = [];
  for (const month of [`${year}-12`, `${year - 1}-12`]) {
    entries.push(
      ...(await whenFree(() => api.listFinanceTransactions({ month, whole_year: true })).catch(
        () => [],
      )),
    );
  }
  return { assets, entries };
}

export function searchBase(base: SearchBase, query: string): SearchBase {
  if (query.trim().length < MIN_QUERY) return { assets: [], entries: [] };
  return {
    assets: base.assets.filter((a) => matchesSearch(query, a.ticker, a.name)).slice(0, MAX_EACH),
    entries: base.entries
      .filter((e) => matchesSearch(query, entryOf(e).name, e.description, e.note))
      .sort((a, b) => b.posted_on.localeCompare(a.posted_on))
      .slice(0, MAX_EACH),
  };
}
